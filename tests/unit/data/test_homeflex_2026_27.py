"""P4-14: Eskom Homeflex 4, 2026/27, billed from its committed publication.

The hand calculations, from the printed rate card only, are in `support/homeflex.py`; they
are shared with the database round trip (`tests/integration/test_homeflex_examples.py`).
These are examples from the rate card, not from bills: every policy they rest on (rounding,
VAT on the subtotal, the export cap's month, sharing by days) is `estimated`, and so is each
charge's VAT treatment (E63, H6), so every bill here is `estimated` and says so.
"""

from decimal import Decimal
from pathlib import Path

import pytest

from munisense.domain.billing import (
    NonMonthlyPeriodError,
    WarningCode,
    calculate_bill,
    calculate_period,
)
from munisense.domain.citations import StatusKind
from munisense.domain.money import Money, VatTable
from munisense.domain.tariffs import TariffVersion
from munisense.provenance.publication import TariffPublication, VatRatePublication, load_bytes
from support.homeflex import (
    ACROSS_JUNE,
    ACROSS_JUNE_PARTS,
    ACROSS_JUNE_TOTALS,
    ACROSS_JUNE_USE,
    CASES,
    SUPPLIER,
    TARIFF,
    Case,
    buckets,
)

ROOT = Path(__file__).resolve().parents[3]
PUBLICATION = ROOT / "data" / "tariffs" / SUPPLIER / TARIFF / "2026-04-01.r1.json"
VAT_FILE = ROOT / "data" / "vat" / "south-africa" / "2018-04-01.r1.json"


def homeflex_4() -> TariffVersion:
    version = load_bytes(PUBLICATION.read_bytes(), TariffPublication).version
    assert version is not None  # r1 is not a withdrawal
    return version


def vat_table() -> VatTable:
    rate = load_bytes(VAT_FILE.read_bytes(), VatRatePublication).version
    assert rate is not None
    return VatTable(rates=(rate,))


def rand(value: str) -> Money:
    return Money(rand=Decimal(value))


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_the_hand_checked_bills(case: Case) -> None:
    bill = calculate_bill(homeflex_4(), case.period, case.profile(), vat_table())
    assert [line.amount for line in bill.lines] == [rand(a) for a in case.lines]
    assert (bill.subtotal, bill.vat, bill.total) == (
        rand(case.subtotal),
        rand(case.vat),
        rand(case.total),
    )
    assert bill.status is StatusKind.ESTIMATED
    codes = {w.code for w in bill.warnings}
    assert {WarningCode.UNVERIFIED_VALUES, WarningCode.UNVERIFIED_ROUNDING_POLICY} <= codes
    assert (WarningCode.UNVERIFIED_EXPORT_CAP in codes) is bool(case.exported)


def test_an_export_above_use_is_credited_only_up_to_use() -> None:
    """July with export: off-peak exports 400 kWh against 310.25 used (the cap, book p28)."""
    case = CASES[1]
    bill = calculate_bill(homeflex_4(), case.period, case.profile(), vat_table())
    credits = [line for line in bill.lines if line.component == "gen_offset_credit"]
    assert [line.quantity for line in credits] == [
        Decimal("10"),
        Decimal("95.5"),
        Decimal("310.25"),
    ]


def test_the_lines_are_the_rate_card_charges_in_order() -> None:
    bill = calculate_bill(homeflex_4(), CASES[0].period, CASES[0].profile(), vat_table())
    assert [line.component for line in bill.lines] == [
        "active_energy",
        "active_energy",
        "active_energy",
        "legacy",
        "network_demand",
        "ancillary_service",
        "service_and_administration",
        "network_capacity",
        "generation_capacity",
    ]
    assert [line.quantity for line in bill.lines[3:]] == [Decimal("532.75")] * 3 + [Decimal(31)] * 3


def test_a_period_across_1_june_is_cut_at_the_season_change() -> None:
    """15 May to 14 June 2026: priced as 17 low-demand and 14 high-demand days, each
    period's kWh shared by days (the warning says so: Eskom bills each season's metering)."""
    bill = calculate_period([homeflex_4()], ACROSS_JUNE, buckets(ACROSS_JUNE_USE), vat_table())
    assert [(p.period.start, p.period.end) for p in bill.parts] == [
        (period.start, period.end) for period, *_ in ACROSS_JUNE_PARTS
    ]
    for part, (_, lines, subtotal, vat, total) in zip(bill.parts, ACROSS_JUNE_PARTS, strict=True):
        assert [line.amount for line in part.lines] == [rand(a) for a in lines]
        assert (part.subtotal, part.vat, part.total) == (rand(subtotal), rand(vat), rand(total))
    assert [part.consumption_kwh for part in bill.parts] == [
        Decimal("279.677370"),
        Decimal("230.322630"),
    ]
    assert (bill.subtotal, bill.vat, bill.total) == tuple(rand(v) for v in ACROSS_JUNE_TOTALS)
    codes = {w.code for w in bill.warnings}
    assert WarningCode.TIME_OF_USE_SHARED_ACROSS_SEASONS in codes
    assert WarningCode.UNVERIFIED_BILLING_POLICY in codes
    assert bill.status is StatusKind.ESTIMATED


def test_exports_across_1_june_are_refused() -> None:
    """The credit is capped by each month's use in each period; a period cut at 1 June
    cannot show that, so exports on it are refused, not shared out (P4-8): bill each
    calendar month on its own."""
    usage = buckets(ACROSS_JUNE_USE, {"standard": "20"})
    with pytest.raises(NonMonthlyPeriodError, match="one calendar month"):
        calculate_period([homeflex_4()], ACROSS_JUNE, usage, vat_table())
