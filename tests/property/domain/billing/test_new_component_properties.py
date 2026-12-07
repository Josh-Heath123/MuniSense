"""P1's engine properties, run over the P4 components (P4-14). Rates and kWh are generated.

`test_engine_properties.py` (P1) proves these for fixed, block, levy and free-basic bills;
`test_tou_properties.py` (P4-7, P4-8) carries over "never negative", VAT adding up, moving
use and splitting for time-of-use energy and the export credit. Here the rest of P1's set
runs over bills that mix a fixed charge, time-of-use energy, an export credit (capped at the
use in its period) and a quantity charge, each with its own VAT treatment, under any of the
rounding policies P1 draws:

1. line amounts, the subtotal, VAT and the total match an independent calculation, and a
   bill is refused as negative exactly when that calculation's total is negative;
2. more use in any period, or a larger quantity, never lowers the bill (beyond rounding);
3. extreme values end in a bill or a `DomainError`, never another exception.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from hypothesis import given, settings
from hypothesis import strategies as st

from munisense.domain.base import DomainError
from munisense.domain.billing import (
    Bill,
    BillingPeriod,
    CustomerQuantities,
    NegativeBillError,
    TimeOfUseBuckets,
    calculate_bill,
)
from munisense.domain.money import Quantisation, RoundingMode, RoundingPolicy, VatApplication
from munisense.domain.tariffs import (
    Component,
    ExportCap,
    Quantity,
    TariffVersion,
    TouPeriod,
    VatTreatment,
)
from support.builders import (
    fixture_billing_policy,
    fixture_calendar,
    fixture_export_credit,
    fixture_fixed,
    fixture_policy,
    fixture_quantity_charge,
    fixture_tou_energy,
    fixture_vat_table,
    fixture_version,
)

VAT = fixture_vat_table()  # 12.5%
FRACTION = Decimal("0.125")
CALENDAR = fixture_calendar()
PERIODS = (TouPeriod.PEAK, TouPeriod.STANDARD, TouPeriod.OFF_PEAK)
SEASONS = ("high", "low")
CENT = Decimal("0.01")
WIDE = 200

cents = st.integers(0, 100_000).map(lambda c: Decimal(c).scaleb(-2))  # up to R1,000
kwh = st.integers(0, 2_000_000).map(lambda k: Decimal(k).scaleb(-3))  # up to 2,000 kWh
kva = st.integers(0, 1_000_000).map(lambda k: Decimal(k).scaleb(-3))  # up to 1,000 kVA
treatments = st.sampled_from(list(VatTreatment))
months = st.integers(0, 11).map(lambda m: date(2026 + (6 + m) // 12, (6 + m) % 12 + 1, 1))
POINTS = [
    Quantisation(step=CENT, mode=mode)
    for mode in (
        RoundingMode.HALF_UP,
        RoundingMode.HALF_EVEN,
        RoundingMode.FLOOR,
        RoundingMode.CEILING,
    )
]
policies = st.builds(
    lambda point, per_line, line_rounded: fixture_policy(
        line_amount=point if line_rounded else None,
        vat_application=VatApplication.PER_LINE if per_line else VatApplication.ON_SUBTOTAL,
        vat_amount=point,
        total=point,
    ),
    st.sampled_from(POINTS),
    st.booleans(),
    st.booleans(),
)


def _month(first: date) -> BillingPeriod:
    nxt = date(first.year + first.month // 12, first.month % 12 + 1, 1)
    return BillingPeriod(start=first, end=nxt)


def _season(first: date) -> str:
    return "high" if 6 <= first.month <= 8 else "low"  # the fixture calendar's seasons


def _rates(values: list[Decimal]) -> dict[tuple[str, TouPeriod], str]:
    return {
        (season, period): str(values[i * 3 + j])
        for i, season in enumerate(SEASONS)
        for j, period in enumerate(PERIODS)
    }


@dataclass(frozen=True)
class Case:
    fixed: Decimal  # rand per month
    energy: list[Decimal]  # c/kWh, high then low, peak, standard, off-peak
    energy_vat: VatTreatment
    credit: list[Decimal] | None  # c/kWh, as `energy`
    credit_vat: VatTreatment
    quantity_rate: Decimal | None  # R/kVA/month
    quantity_vat: VatTreatment
    quantity: Decimal
    policy: RoundingPolicy
    first: date
    used: list[Decimal]
    exported: list[Decimal]

    def tariff(self) -> TariffVersion:
        components: list[Component] = [
            fixture_fixed(str(self.fixed)),
            fixture_tou_energy(_rates(self.energy), vat=self.energy_vat),
        ]
        if self.credit is not None:
            components.append(fixture_export_credit(_rates(self.credit), vat=self.credit_vat))
        if self.quantity_rate is not None:
            components.append(
                fixture_quantity_charge(str(self.quantity_rate), vat=self.quantity_vat)
            )
        billing = (
            fixture_billing_policy(export_cap=ExportCap.USE_IN_PERIOD_PER_CALENDAR_MONTH)
            if self.credit is not None
            else None
        )
        return fixture_version(
            *components, tou_calendar=CALENDAR, policy=self.policy, billing=billing
        )

    def bill(self, used: list[Decimal] | None = None, quantity: Decimal | None = None) -> Bill:
        profile = TimeOfUseBuckets(
            used_kwh=dict(zip(PERIODS, used or self.used, strict=True)),
            # Exports, even zero, only where there is a credit: without one they are refused.
            exported_kwh=(
                dict(zip(PERIODS, self.exported, strict=True)) if self.credit is not None else {}
            ),
        )
        given = self.quantity if quantity is None else quantity
        quantities = (
            CustomerQuantities(annual_utilised_capacity_kva=given)
            if self.quantity_rate is not None
            else None
        )
        return calculate_bill(
            self.tariff(), _month(self.first), profile, VAT, quantities=quantities
        )


@st.composite
def cases(draw: st.DrawFn, *, same_vat: bool = False, credit_below_energy: bool = False) -> Case:
    energy = draw(st.lists(cents, min_size=6, max_size=6))
    credit = draw(st.none() | st.lists(cents, min_size=6, max_size=6))
    if credit is not None and credit_below_energy:
        credit = [min(c, e) for c, e in zip(credit, energy, strict=True)]
    energy_vat = draw(treatments)
    has_quantity = draw(st.booleans())
    return Case(
        fixed=draw(cents),
        energy=energy,
        energy_vat=energy_vat,
        credit=credit,
        credit_vat=energy_vat if same_vat else draw(treatments),
        quantity_rate=draw(cents) if has_quantity else None,
        quantity_vat=draw(treatments),
        quantity=draw(kva),
        policy=draw(policies),
        first=draw(months),
        used=draw(st.lists(kwh, min_size=3, max_size=3)),
        exported=(
            draw(st.lists(kwh, min_size=3, max_size=3)) if credit is not None else [Decimal(0)] * 3
        ),
    )


def _quantised(value: Decimal, point: Quantisation | None) -> Decimal:
    # As P1's: a negative amount is rounded as its magnitude, then negated (`Money.quantised`;
    # for floor and ceiling this differs from rounding the signed value; TD-10).
    if point is None:
        return value
    return -point.apply(-value) if value < 0 else point.apply(value)


def _expected(case: Case) -> tuple[list[tuple[Decimal, VatTreatment]], Decimal]:
    """Every line (amount, VAT treatment) and the subtotal, worked out from the inputs
    alone: the fixed charge for a whole month; one energy line per period with use; the
    quantity x its rate; and per period a credit of the smaller of the kWh exported and
    used, at the credit rate, rounded as a charge and negated."""
    point = case.policy.line_amount
    offset = 0 if _season(case.first) == "high" else 3
    lines = [(_quantised(case.fixed, point), VatTreatment.STANDARD)]
    with localcontext(prec=WIDE):
        for j, used in enumerate(case.used):
            if used > 0:
                amount = _quantised(used * case.energy[offset + j] / 100, point)
                lines.append((amount, case.energy_vat))
        if case.quantity_rate is not None:
            lines.append((_quantised(case.quantity * case.quantity_rate, point), case.quantity_vat))
        if case.credit is not None:
            for j, (exported, used) in enumerate(zip(case.exported, case.used, strict=True)):
                credited = min(exported, used)
                if credited > 0:
                    amount = -_quantised(credited * case.credit[offset + j] / 100, point)
                    lines.append((amount, case.credit_vat))
        subtotal = sum((amount for amount, _ in lines), Decimal(0))
    return lines, subtotal


@settings(max_examples=80)
@given(cases())
def test_amounts_and_vat_match_an_independent_calculation(case: Case) -> None:
    lines, subtotal = _expected(case)
    with localcontext(prec=WIDE):
        standard = [amount for amount, treatment in lines if treatment is VatTreatment.STANDARD]
        exact_vat = sum(standard, Decimal(0)) * FRACTION
    point = case.policy.vat_amount
    half = point is not None and point.mode in {RoundingMode.HALF_UP, RoundingMode.HALF_EVEN}
    per_line = CENT / 2 if half else CENT  # P1's allowance for VAT rounded on each line
    try:
        bill = case.bill()
    except NegativeBillError:
        # Refused as negative only when the independent total is negative (on the subtotal
        # exactly; per line within the VAT rounding allowance).
        if case.policy.vat_application is VatApplication.ON_SUBTOTAL:
            vat = _quantised(exact_vat, point)
            assert _quantised(subtotal + vat, case.policy.total) < 0
        else:
            assert subtotal + exact_vat < per_line * len(standard) + CENT
        return
    assert sorted(line.amount.rand for line in bill.lines) == sorted(a for a, _ in lines)
    assert bill.subtotal.rand == subtotal
    if case.policy.vat_application is VatApplication.ON_SUBTOTAL:
        assert bill.vat.rand == _quantised(exact_vat, point)
    else:
        assert abs(bill.vat.rand - exact_vat) <= per_line * len(standard)
    assert bill.total.rand == _quantised(bill.subtotal.rand + bill.vat.rand, case.policy.total)
    assert bill.total.rand >= 0


@settings(max_examples=60)
@given(
    cases(same_vat=True, credit_below_energy=True),
    st.integers(0, 2),
    kwh,
    kva,
)
def test_more_use_or_a_larger_quantity_never_lowers_the_bill(
    case: Case, period: int, more: Decimal, larger: Decimal
) -> None:
    """With each credit rate no higher than its energy rate and the same VAT treatment
    (otherwise a credit can outweigh the energy it is capped by, through VAT alone), more
    kWh in a period never lowers the bill, beyond the rounding of the two lines that change,
    VAT and the total; a larger quantity never lowers it at all."""
    try:
        before = case.bill()
    except NegativeBillError:
        return  # credit rates equal to energy rates can leave nothing but the credit
    used = list(case.used)
    used[period] += more
    after = case.bill(used=used)
    roundings = 2 * 2 + 2 + 2  # energy and credit lines, before and after; VAT; total
    allowance = CENT * roundings * (1 + FRACTION)
    assert after.total.rand >= before.total.rand - allowance
    if case.quantity_rate is not None:
        bigger = case.bill(quantity=case.quantity + larger)
        assert bigger.subtotal.rand >= before.subtotal.rand
        assert bigger.total.rand >= before.total.rand - CENT * 2 * (1 + FRACTION)


exponent_edge = st.builds(
    lambda digits, exponent: Decimal(f"{digits}E{exponent}"),
    st.integers(1, 10**20),
    st.integers(-60, 40),
)


@settings(max_examples=80)
@given(exponent_edge, exponent_edge, exponent_edge, exponent_edge, exponent_edge, policies)
def test_extreme_values_end_in_a_bill_or_a_domain_error(
    used: Decimal,
    energy: Decimal,
    credit: Decimal,
    quantity: Decimal,
    quantity_rate: Decimal,
    policy: RoundingPolicy,
) -> None:
    """P1's property over the new components: values up to the edge of ExactDecimal (60
    digits, exponent +-60); any exception other than a `DomainError` fails the test."""
    try:
        tariff = fixture_version(
            fixture_tou_energy(_rates([energy] * 6)),
            fixture_export_credit(_rates([credit] * 6)),
            fixture_quantity_charge(str(quantity_rate)),
            tou_calendar=CALENDAR,
            policy=policy,
            billing=fixture_billing_policy(export_cap=ExportCap.USE_IN_PERIOD_PER_CALENDAR_MONTH),
        )
        profile = TimeOfUseBuckets(
            used_kwh=dict.fromkeys(PERIODS, used), exported_kwh=dict.fromkeys(PERIODS, used)
        )
        quantities = CustomerQuantities(annual_utilised_capacity_kva=quantity)
    except ValueError:
        return  # the values themselves are out of range: refused at construction
    try:
        bill = calculate_bill(tariff, _month(date(2026, 7, 1)), profile, VAT, quantities=quantities)
    except DomainError:
        return
    assert bill.total.rand >= 0
    assert Quantity.ANNUAL_UTILISED_CAPACITY_KVA in quantities.given()
