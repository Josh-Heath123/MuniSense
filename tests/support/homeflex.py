"""P4-14: hand-checked Eskom Homeflex 4 bills, 2026/27, from the rate card (not from bills).

Shared by the file test (`tests/unit/data/test_homeflex_2026_27.py`) and the database round
trip (`tests/integration/test_homeflex_examples.py`), so both check the same cents.

Printed values used (book = Eskom Tariffs and Charges Booklet 2026/2027, PDF pages):

- active energy, c/kWh, book p28: high-demand season peak 736.61, standard 225.38,
  off-peak 165.94; low-demand season peak 343.09, standard 213.49, off-peak 165.94
- Gen-offset Homeflex credit, c/kWh, book p43: high 707.51, 201.65, 142.70;
  low 318.39, 189.87, 142.70
- legacy 24.78, network demand 28.68, ancillary service 0.45 c/kWh (book p28)
- Homeflex 4, R/POD/day (book p28): service and administration 5.74, network capacity 9.08,
  generation capacity 0.71
- high-demand season 1 June to 31 August (book p8); VAT 15% (VAT 404 p15); prices exclude
  VAT
- estimated policies: lines to cents half up; VAT once on the subtotal, to cents half up;
  exports credited up to the kWh used in the same period that calendar month; a period
  across a season change is cut there and each time-of-use period's kWh are shared by days,
  by a cumulative factor rounded to millionths half up (the last part takes the rest)

Each case: billing period, kWh used and exported per period, every line's amount in the
bill's order (active energy peak, standard, off-peak; legacy; network demand; ancillary
service; service and administration; network capacity; generation capacity; then each
credit), subtotal, VAT and total.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from munisense.domain.billing import BillingPeriod, TimeOfUseBuckets
from munisense.domain.tariffs import TouPeriod

SUPPLIER = "eskom-direct"
TARIFF = "homeflex-4"
PERIODS = {"peak": TouPeriod.PEAK, "standard": TouPeriod.STANDARD, "off_peak": TouPeriod.OFF_PEAK}


def buckets(used: dict[str, str], exported: dict[str, str] | None = None) -> TimeOfUseBuckets:
    return TimeOfUseBuckets(
        used_kwh={PERIODS[p]: Decimal(v) for p, v in used.items()},
        exported_kwh={PERIODS[p]: Decimal(v) for p, v in (exported or {}).items()},
    )


@dataclass(frozen=True)
class Case:
    name: str
    period: BillingPeriod
    used: dict[str, str]
    exported: dict[str, str]
    lines: list[str]
    subtotal: str
    vat: str
    total: str

    def profile(self) -> TimeOfUseBuckets:
        return buckets(self.used, self.exported)


JULY = BillingPeriod(start=date(2026, 7, 1), end=date(2026, 8, 1))  # high-demand, 31 days
OCTOBER = BillingPeriod(start=date(2026, 10, 1), end=date(2026, 11, 1))  # low-demand, 31 days
JULY_USE = {"peak": "42.5", "standard": "180", "off_peak": "310.25"}  # 532.75 kWh
OCTOBER_USE = {"peak": "38", "standard": "165.4", "off_peak": "289"}  # 492.4 kWh

# The fixed charges are per day: 31 days x R5.74 = 177.94, x R9.08 = 281.48, x R0.71 = 22.01.
CASES = [
    # July 2026 (high-demand season), no export:
    #   peak 42.5 x 7.3661 = 313.05925 -> 313.06; standard 180 x 2.2538 = 405.684 -> 405.68;
    #   off-peak 310.25 x 1.6594 = 514.82885 -> 514.83
    #   532.75 kWh: legacy x 0.2478 = 132.01545 -> 132.02; network demand x 0.2868 = 152.7927
    #   -> 152.79; ancillary x 0.0045 = 2.397375 -> 2.40
    #   subtotal 2002.21; VAT 15% = 300.3315 -> 300.33; total 2302.54
    Case(
        "July, high-demand, no export",
        JULY,
        JULY_USE,
        {},
        ["313.06", "405.68", "514.83", "132.02", "152.79", "2.40", "177.94", "281.48", "22.01"],
        "2002.21",
        "300.33",
        "2302.54",
    ),
    # July 2026 with export; off-peak exports 400 kWh but used 310.25, so 310.25 is credited:
    #   peak 10 x 7.0751 = 70.751 -> -70.75; standard 95.5 x 2.0165 = 192.57575 -> -192.58;
    #   off-peak 310.25 x 1.4270 = 442.72675 -> -442.73
    #   subtotal 2002.21 - 706.06 = 1296.15; VAT 15% = 194.4225 -> 194.42; total 1490.57
    Case(
        "July, high-demand, export (off-peak capped at use)",
        JULY,
        JULY_USE,
        {"peak": "10", "standard": "95.5", "off_peak": "400"},
        [
            "313.06",
            "405.68",
            "514.83",
            "132.02",
            "152.79",
            "2.40",
            "177.94",
            "281.48",
            "22.01",
            "-70.75",
            "-192.58",
            "-442.73",
        ],
        "1296.15",
        "194.42",
        "1490.57",
    ),
    # October 2026 (low-demand season), no export:
    #   peak 38 x 3.4309 = 130.3742 -> 130.37; standard 165.4 x 2.1349 = 353.11246 -> 353.11;
    #   off-peak 289 x 1.6594 = 479.5666 -> 479.57
    #   492.4 kWh: legacy x 0.2478 = 122.01672 -> 122.02; network demand x 0.2868 =
    #   141.22032 -> 141.22; ancillary x 0.0045 = 2.2158 -> 2.22
    #   subtotal 1709.94; VAT 15% = 256.491 -> 256.49; total 1966.43
    Case(
        "October, low-demand, no export",
        OCTOBER,
        OCTOBER_USE,
        {},
        ["130.37", "353.11", "479.57", "122.02", "141.22", "2.22", "177.94", "281.48", "22.01"],
        "1709.94",
        "256.49",
        "1966.43",
    ),
    # October 2026 with export (under use in both periods):
    #   standard 120 x 1.8987 = 227.844 -> -227.84; off-peak 15 x 1.4270 = 21.405 -> -21.41
    #   subtotal 1709.94 - 249.25 = 1460.69; VAT 15% = 219.1035 -> 219.10; total 1679.79
    Case(
        "October, low-demand, export",
        OCTOBER,
        OCTOBER_USE,
        {"standard": "120", "off_peak": "15"},
        [
            "130.37",
            "353.11",
            "479.57",
            "122.02",
            "141.22",
            "2.22",
            "177.94",
            "281.48",
            "22.01",
            "-227.84",
            "-21.41",
        ],
        "1460.69",
        "219.10",
        "1679.79",
    ),
]

# 15 May to 14 June 2026 (31 days), across 1 June: 17 low-demand days, then 14 high-demand.
# Factor 17/31 = 0.548387096... -> 0.548387. Each period's kWh x 0.548387 is May's share;
# June takes the rest.
#   peak 40: May 21.93548, June 18.06452; standard 170: 93.22579, 76.77421;
#   off-peak 300: 164.5161, 135.4839; totals May 279.67737, June 230.32263
# May (low-demand, 17 days):
#   peak 21.93548 x 3.4309 = 75.2584... -> 75.26; standard 93.22579 x 2.1349 = 199.0277...
#   -> 199.03; off-peak 164.5161 x 1.6594 = 272.9980... -> 273.00
#   legacy 279.67737 x 0.2478 = 69.3040... -> 69.30; network demand x 0.2868 = 80.2115...
#   -> 80.21; ancillary x 0.0045 = 1.2585... -> 1.26
#   17 days: 97.58, 154.36, 12.07
#   subtotal 962.07; VAT 15% = 144.3105 -> 144.31; total 1106.38
# June (high-demand, 14 days):
#   peak 18.06452 x 7.3661 = 133.0650... -> 133.07; standard 76.77421 x 2.2538 = 173.0337...
#   -> 173.03; off-peak 135.4839 x 1.6594 = 224.8219... -> 224.82
#   legacy 230.32263 x 0.2478 = 57.0739... -> 57.07; network demand x 0.2868 = 66.0565...
#   -> 66.06; ancillary x 0.0045 = 1.0364... -> 1.04
#   14 days: 80.36, 127.12, 9.94
#   subtotal 872.51; VAT 15% = 130.8765 -> 130.88; total 1003.39
# Period: subtotal 1834.58, VAT 275.19, total 2109.77
ACROSS_JUNE = BillingPeriod(start=date(2026, 5, 15), end=date(2026, 6, 15))
ACROSS_JUNE_USE = {"peak": "40", "standard": "170", "off_peak": "300"}
ACROSS_JUNE_PARTS = [
    (
        BillingPeriod(start=date(2026, 5, 15), end=date(2026, 6, 1)),
        ["75.26", "199.03", "273.00", "69.30", "80.21", "1.26", "97.58", "154.36", "12.07"],
        "962.07",
        "144.31",
        "1106.38",
    ),
    (
        BillingPeriod(start=date(2026, 6, 1), end=date(2026, 6, 15)),
        ["133.07", "173.03", "224.82", "57.07", "66.06", "1.04", "80.36", "127.12", "9.94"],
        "872.51",
        "130.88",
        "1003.39",
    ),
]
ACROSS_JUNE_TOTALS = ("1834.58", "275.19", "2109.77")
