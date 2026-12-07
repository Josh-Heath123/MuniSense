"""P1's engine properties, run over the P4 components (P4-14). Rates and kWh are generated.

`test_engine_properties.py` (P1) proves these for fixed, block, levy and free-basic bills;
`test_tou_properties.py` (P4-7, P4-8) carries over "never negative", VAT adding up, moving
use and splitting for time-of-use energy (its splitting property has no credit or quantity
charge), and the credit's cap. Here P1's set runs over bills that mix a fixed charge,
time-of-use energy, an export credit (capped at the use in its period) and a quantity
charge, each with its own VAT treatment, under any of the rounding policies P1 draws:

1. line amounts, the subtotal, VAT and the total match an independent calculation, and a
   bill is refused as negative exactly when that calculation's total is negative;
2. more use in any period, or a larger quantity, never lowers the bill (beyond rounding);
3. splitting a month between two versions with the same rates changes the total by no more
   than rounding (exports on a split month are refused);
4. extreme values end in a bill or a `DomainError`, never another exception.
"""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal, localcontext

import pytest
from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from munisense.domain.base import DomainError
from munisense.domain.billing import (
    Bill,
    BillingPeriod,
    CustomerQuantities,
    NegativeBillError,
    NonMonthlyPeriodError,
    TimeOfUseBuckets,
    calculate_bill,
    calculate_period,
)
from munisense.domain.money import Quantisation, RoundingMode, RoundingPolicy, VatApplication
from munisense.domain.tariffs import (
    Component,
    ExportCap,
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

    def tariff(self, start: date = date(2026, 7, 1), end: date = date(2027, 7, 1)) -> TariffVersion:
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
            *components,
            start=start,
            end=end,
            tou_calendar=CALENDAR,
            policy=self.policy,
            billing=billing,
        )

    def profile(self, used: list[Decimal] | None = None) -> TimeOfUseBuckets:
        return TimeOfUseBuckets(
            used_kwh=dict(zip(PERIODS, used or self.used, strict=True)),
            # Exports, even zero, only where there is a credit: without one they are refused.
            exported_kwh=(
                dict(zip(PERIODS, self.exported, strict=True)) if self.credit is not None else {}
            ),
        )

    def quantities(self, quantity: Decimal | None = None) -> CustomerQuantities | None:
        if self.quantity_rate is None:
            return None
        given = self.quantity if quantity is None else quantity
        return CustomerQuantities(annual_utilised_capacity_kva=given)

    def bill(self, used: list[Decimal] | None = None, quantity: Decimal | None = None) -> Bill:
        return calculate_bill(
            self.tariff(),
            _month(self.first),
            self.profile(used),
            VAT,
            quantities=self.quantities(quantity),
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


@dataclass(frozen=True)
class Line:
    component: str  # the builders' component names
    amount: Decimal
    vat: VatTreatment


def _expected(case: Case) -> tuple[list[Line], Decimal]:
    """Every line and the subtotal, worked out from the inputs alone: the fixed charge for a
    whole month; one energy line per period with use; the quantity x its rate; and per period
    a credit of the smaller of the kWh exported and used, at the credit rate, rounded as a
    charge and negated."""
    point = case.policy.line_amount
    offset = 0 if _season(case.first) == "high" else 3
    lines = [Line("basic", _quantised(case.fixed, point), VatTreatment.STANDARD)]
    with localcontext(prec=WIDE):
        for j, used in enumerate(case.used):
            if used > 0:
                amount = _quantised(used * case.energy[offset + j] / 100, point)
                lines.append(Line("tou_energy", amount, case.energy_vat))
        if case.quantity_rate is not None:
            amount = _quantised(case.quantity * case.quantity_rate, point)
            lines.append(Line("network_capacity", amount, case.quantity_vat))
        if case.credit is not None:
            for j, (exported, used) in enumerate(zip(case.exported, case.used, strict=True)):
                credited = min(exported, used)
                if credited > 0:
                    amount = -_quantised(credited * case.credit[offset + j] / 100, point)
                    lines.append(Line("export_credit", amount, case.credit_vat))
        subtotal = sum((line.amount for line in lines), Decimal(0))
    return lines, subtotal


def _by_component(pairs: list[tuple[str, Decimal]]) -> dict[str, list[Decimal]]:
    grouped: dict[str, list[Decimal]] = {}
    for component, amount in pairs:
        grouped.setdefault(component, []).append(amount)
    return {component: sorted(amounts) for component, amounts in grouped.items()}


def _negative(application: VatApplication) -> Case:
    """A credit rate above its energy rate, nothing else: the bill is negative."""
    return Case(
        fixed=Decimal(0),
        energy=[Decimal(0)] * 6,
        energy_vat=VatTreatment.STANDARD,
        credit=[Decimal(100)] * 6,
        credit_vat=VatTreatment.STANDARD,
        quantity_rate=None,
        quantity_vat=VatTreatment.STANDARD,
        quantity=Decimal(0),
        policy=fixture_policy(vat_application=application),
        first=date(2026, 7, 1),
        used=[Decimal(1), Decimal(0), Decimal(0)],
        exported=[Decimal(1), Decimal(0), Decimal(0)],
    )


@settings(max_examples=80)
@given(cases())
# The refusal, deterministically, under both VAT applications (its branch is rare when drawn).
@example(_negative(VatApplication.ON_SUBTOTAL))
@example(_negative(VatApplication.PER_LINE))
def test_amounts_and_vat_match_an_independent_calculation(case: Case) -> None:
    lines, subtotal = _expected(case)
    with localcontext(prec=WIDE):
        standard = [line.amount for line in lines if line.vat is VatTreatment.STANDARD]
        exact_vat = sum(standard, Decimal(0)) * FRACTION
    point = case.policy.vat_amount
    half = point is not None and point.mode in {RoundingMode.HALF_UP, RoundingMode.HALF_EVEN}
    per_line = CENT / 2 if half else CENT  # P1's allowance for VAT rounded on each line
    try:
        bill = case.bill()
    except NegativeBillError:
        event("refused as negative")
        # Refused as negative only when the independent total is negative (on the subtotal
        # exactly; per line within the VAT rounding allowance).
        if case.policy.vat_application is VatApplication.ON_SUBTOTAL:
            vat = _quantised(exact_vat, point)
            assert _quantised(subtotal + vat, case.policy.total) < 0
        else:
            assert subtotal + exact_vat < per_line * len(standard) + CENT
        return
    # Each amount belongs to its component, and so to that component's VAT treatment.
    assert _by_component([(line.component, line.amount.rand) for line in bill.lines]) == (
        _by_component([(line.component, line.amount) for line in lines])
    )
    assert {line.component: line.vat_treatment for line in bill.lines} == {
        line.component: line.vat for line in lines
    }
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
    VAT and the total; a larger quantity never lowers it at all. Such a bill is never
    negative, so a refusal here fails the test."""
    before = case.bill()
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


HALF_CENT = Decimal("0.005")
FACTOR_STEP = Decimal("0.000001")  # the fixture policy's pro-rating point


@settings(max_examples=60)
@given(cases(), st.integers(1, 27))
def test_splitting_a_month_changes_the_total_by_no_more_than_rounding(case: Case, cut: int) -> None:
    """P1's splitting property over the new components: one month inside one season, split
    at a day between two versions with the same rates (fixed charge, time-of-use energy, an
    export credit and a quantity charge, each with its VAT treatment), totals the unsplit
    bill within R0.005 per rounding, plus the monthly values (the fixed charge and the
    quantity charge, scaled by each part's month fraction rounded to millionths) times the
    two fractions' rounding. kWh are shared by a cumulative factor, so they add up exactly.
    Positive exports cannot be shared: on a split month they are refused (P4-8)."""
    split_case = replace(case, policy=fixture_policy())  # P1's: cents half up, on the subtotal
    month = _month(case.first)
    middle = case.first + timedelta(days=cut)
    versions = [
        split_case.tariff(end=middle),
        split_case.tariff(start=middle),
    ]
    exporting = case.credit is not None and any(e > 0 for e in case.exported)
    if exporting:
        event("exports on a split month refused")
        with pytest.raises(NonMonthlyPeriodError):
            calculate_period(
                versions, month, split_case.profile(), VAT, quantities=split_case.quantities()
            )
        split_case = replace(split_case, exported=[Decimal(0)] * 3)
    whole = split_case.bill()  # no exports here, so no credit: a refusal fails the test
    split = calculate_period(
        versions, month, split_case.profile(), VAT, quantities=split_case.quantities()
    )
    monthly = case.fixed + (
        case.quantity * case.quantity_rate if case.quantity_rate is not None else Decimal(0)
    )
    roundings = len(whole.lines) + sum(len(part.lines) for part in split.parts) + 2 * 3
    factors = monthly * FACTOR_STEP * (1 + FRACTION)  # two fractions, each within half a step
    assert abs(split.total.rand - whole.total.rand) <= HALF_CENT * roundings + factors
    assert sum((part.consumption_kwh for part in split.parts), Decimal(0)) == sum(
        case.used, Decimal(0)
    )


exponent_edge = st.builds(
    lambda digits, exponent: Decimal(f"{digits}E{exponent}"),
    st.integers(1, 10**20),
    st.integers(-60, 40),
)


@settings(max_examples=80)
@given(exponent_edge, exponent_edge, exponent_edge, exponent_edge, exponent_edge, policies)
# Ordinary values, which must give a bill (the property is not only refusals) ...
@example(Decimal(100), Decimal(200), Decimal(100), Decimal(5), Decimal(50), fixture_policy())
# ... and P1's low edge of the rate's exponent, where cents become rand below the exact range.
@example(Decimal(100), Decimal("1E-60"), Decimal("1E-60"), Decimal(1), Decimal(1), fixture_policy())
@example(Decimal(100), Decimal("1E-59"), Decimal("1E-60"), Decimal(1), Decimal(1), fixture_policy())
@example(
    Decimal(100),
    Decimal("1E-58"),
    Decimal("1E-59"),
    Decimal(1),
    Decimal(1),
    fixture_policy(line_amount=None),
)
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
        event("a domain error")
        return
    event("a bill")
    assert bill.total.rand >= 0
    with localcontext(prec=WIDE):  # exactly: these amounts can have 60 digits
        lines_total = sum((line.amount.rand for line in bill.lines), Decimal(0))
    assert bill.subtotal.rand == lines_total
