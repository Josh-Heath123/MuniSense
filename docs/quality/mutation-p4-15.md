# Mutation testing: `domain.billing` and the time-of-use code (P4-15)

Run on 2026-12-07 with mutmut 3.8.1, as E61 asks at the P4 gate: the engine changed in P4, so mutation testing is re-run over `domain.billing` **and** the new time-of-use code ("the calendar, holiday treatment and interval classification, wherever they live"). That code is:
- `domain/tariffs/time_of_use.py`: the calendar, its day schedules and holiday treatment;
- `domain/tariffs/version.py`: the version's checks that tie its components to the calendar, among them holiday-list coverage (`_check_holiday_coverage`), rates per season and period (`_check_time_of_use_rates`), season-limited charges (`_check_quantity_charges`), seasons agreeing with the calendar (`_check_calendar`) and the export credit (`_check_export_credit`);
- `domain/tariffs/components.py`: the time-of-use rate tables (`_PerPeriodRates`, used by `TimeOfUseEnergy` and `ExportCredit`), `QuantityCharge`, and the calendar's season-coverage check (`check_covers_the_year_once`);
- `domain/billing/intervals.py` and `domain/billing/consumption.py`: interval classification and the readings and buckets models.

`components.py` and `version.py` also hold P1 code. The whole of both modules was mutated, and every survivor in them is reviewed below. `domain/tariffs/tou_period.py` holds only the `TouPeriod` enum, so there is nothing to mutate. Each mutant is tested against the same tests as at P1 (`tests/unit/domain/`, `tests/property/domain/`, `tests/unit/data/`; configuration in `pyproject.toml`, `[tool.mutmut]`).

## How it was run

- **On copies outside the repository folder**: `git archive` of `main` (175ff30) and later of the branch, unpacked into the session's scratch folder, with a virtual environment outside the repository. No `mutants/` folder was made in the repository folder (E62, E64).
- **Caches** (the open question from the P2 gate): after the runs, the clones held no `.hypothesis/`, `.pytest_cache/`, `.mypy_cache/` or `.ruff_cache/` folders; those are the folders checked. They held `mutants/` (mutmut's working copy) and, where pytest had been run directly in a clone, `__pycache__/` folders. The repository folder gained none of these.
- **Lifted, the reported run.** mutmut 3 does not mutate decorated functions (Pydantic validators and properties). That is where the calendar checks that it covers the day and the year once, the readings check that they are on a grid without gaps, and the version checks itself. So, in a copy only, each decorated method's body was moved unchanged into a plain module-level function that the method calls (the script is at the end), in `consumption.py`, `time_of_use.py`, `components.py` and `version.py`. The domain tests pass unchanged on that copy: 833 passed (`pytest -q -m "not db"` over the three test folders). The repository's code is not changed.
- **Plain.** The repository's configuration, as `uv run mutmut run` runs it, on a clone of the branch's working tree (decorated functions not mutated).
- **Review.** Every survivor was reviewed (below). New tests kill 15 of them, and each was re-run against the new tests (`mutmut run <names>`).

## Scores

Lifted run, after the new tests:

| Module | Mutants | Killed | Survived: message text | equivalent | accepted, contrived | **Score** |
| --- | --- | --- | --- | --- | --- | --- |
| `billing.consumption` (readings and buckets) | 94 | 82 | 10 | 2 | 0 | **87.2%** |
| `billing.engine` | 1,083 | 988 | 79 | 15 | 1 | **91.2%** |
| `billing.errors` | 2 | 2 | 0 | 0 | 0 | **100.0%** |
| `billing.intervals` (interval classification) | 123 | 120 | 2 | 1 | 0 | **97.6%** |
| `billing.prepaid` | 571 | 506 | 59 | 6 | 0 | **88.6%** |
| `billing.splitting` | 518 | 465 | 33 | 19 | 1 | **89.8%** |
| `tariffs.components` | 197 | 153 | 41 | 1 | 2 | **77.7%** |
| `tariffs.time_of_use` (calendar, holidays) | 149 | 125 | 16 | 8 | 0 | **83.9%** |
| `tariffs.version` | 173 | 141 | 32 | 0 | 0 | **81.5%** |
| **All** | **2,910** | **2,582** | **272** | **52** | **4** | **88.7%** |

Score = killed / all mutants. No mutant timed out.

- **`tariffs.components` is under the P1 target of 80%.** 41 of its 44 survivors are message text, mostly in P1 validators that mutmut reached only through lifting. Of its time-of-use parts:
  - `check_covers_the_year_once`: 30 of 30 killed;
  - `QuantityCharge`: 16 of 17, the survivor message text;
  - `_PerPeriodRates`: 16 of 23, every survivor message text or an unreachable path.
- **No surviving mutant changes a bill's value, a refusal's error type, or a line's description or sources** for any input a published or realistic tariff can give. The four "accepted, contrived" mutants do so only for inputs no tariff has, and there they refuse rather than mis-price (see below).

Plain run (the repository's configuration; decorated functions not mutated), after the new tests: **2,638 mutants, 2,363 killed, 275 survived, 89.6%**.
- `tariffs.components`: 101 mutants, 81.2%.
- `tariffs.version`: 158 mutants, 84.8%.
- `tariffs.time_of_use`: 69 mutants, 81.2%.
- `billing.consumption`: 13 mutants, 76.9% (its validators hold most of its logic).
- Every other module as in the lifted run.

Every plain survivor is also a lifted survivor, so each is classified below.

| | P1 gate | P2 gate | P4 gate (lifted) |
| --- | --- | --- | --- |
| Scope | `domain.billing` | `domain.billing` | + `time_of_use.py`, `components.py`, `version.py`, decorated functions |
| Mutants | 1,530 | 1,530 | 2,910 |
| Killed | 1,380 (1 timed out) | 1,380 | 2,582 |
| Score | 90.2% | 90.2% | 88.7% |

On `domain.billing` alone, the lifted score is 90.5% (2,163 of 2,391).

## Survivors that tests should catch: 15, now killed

| Mutant | Change | New or extended test |
| --- | --- | --- |
| `intervals._table_13` | the minute table starts one minute early, so 23:58 keeps "run to midnight" | `test_a_boundary_one_minute_from_midnight_is_found[23:59]` |
| `intervals._table_14` | the table stops at minute 2, so 00:00 and 00:01 keep "run to midnight" | `test_a_boundary_one_minute_from_midnight_is_found[00:01]` |
| `intervals._table_28` | a run's last minute ends one minute late | both of the above |
| `splitting.calculate_period_48` | exports from readings refused even on one part | `test_exports_from_a_month_of_readings_through_calculate_period_are_credited` |
| `splitting.calculate_period_84` | exports of 1 kWh or less over two whole months accepted | `test_exports_over_more_than_one_calendar_month_are_refused` (0.5 kWh) |
| `engine._quantity_lines_37` | a pro-rated quantity line says "1 month" | `test_a_part_month_is_pro_rated_like_any_monthly_value` |
| `engine._quantity_lines_44` | a charge for every season gets the season label and sources beside a season-limited one | `test_only_the_season_limited_charge_names_its_season` |
| `engine._quantity_lines_32`, `_33` | "off_peak" or "offXX-XXpeak" in a measured-periods description | `test_the_measured_periods_are_shown_on_the_line[periods1]` |
| `engine._time_of_use_lines_47`, `_export_lines_58` | energy and credit lines lose their season sources | `test_energy_and_credit_lines_cite_their_season` |
| `engine._export_lines_27`, `_29` | `min(exported, None)`, a `TypeError`, for a period the calendar lacks | `test_a_credit_on_a_calendar_without_a_standard_period` |
| `version._check_calendar_20` | `continue` → `break`: a seasonal component after any other component is not checked against the calendar | `test_a_seasonal_season_with_other_days_is_refused` (another component first) |
| `version._check_time_of_use_rates_4` | `continue` → `break`: time-of-use rates after any other component are not checked | `test_a_rate_is_needed_for_every_period_of_every_season` (a fixed charge first) |

## Every remaining survivor, reviewed

### Message text only (272)

These change only the text of an error or warning, or blank it. They do not change which error is raised or which warning code is given. Tests assert error types and warning codes, which is what callers act on; the wording is for people. This is the same class as at P1 (120 then). Some are on paths the validators make unreachable (`AssertionError` messages in `season_for`, `schedule_for` and `rate_for`). Every name is listed at the end of this section.

| Function | Survivors |
| --- | --- |
| `billing.consumption.IntervalReadings._a_grid_without_gaps` (validator) | 4 |
| `billing.consumption.TimeOfUseBuckets._exported_only_where_used` (validator) | 4 |
| `billing.consumption.require_period_total` | 2 |
| `billing.engine._calendar_season` | 3 |
| `billing.engine._check_calculable` | 12 |
| `billing.engine._check_eligibility` | 11 |
| `billing.engine._seasons` | 4 |
| `billing.engine._time_of_use` | 13 |
| `billing.engine._warnings` | 16 |
| `billing.engine._words` | 2 |
| `billing.engine.check_price_basis` | 5 |
| `billing.engine.price_part` | 3 |
| `billing.engine.read_consumption` | 10 |
| `billing.intervals.classify` | 2 |
| `billing.prepaid._Walk.finish` | 5 |
| `billing.prepaid._check` | 17 |
| `billing.prepaid._check_purchase` | 9 |
| `billing.prepaid._check_whole_steps` | 2 |
| `billing.prepaid._fixed_charges` | 6 |
| `billing.prepaid._warnings` | 10 |
| `billing.prepaid.calculate_month` | 8 |
| `billing.prepaid.calculate_purchase` | 2 |
| `billing.splitting._check_each_season_has_the_periods` | 3 |
| `billing.splitting._check_versions` | 12 |
| `billing.splitting._refuse_exports_over_parts` | 4 |
| `billing.splitting._warnings` | 11 |
| `billing.splitting.calculate_period` | 3 |
| `tariffs.components.Block._per_kwh` (validator) | 3 |
| `tariffs.components.FixedCharge._per_day_or_month` (validator) | 3 |
| `tariffs.components.FlatEnergy._per_kwh` (validator) | 3 |
| `tariffs.components.FreeBasicAllocation._positive` (validator) | 5 |
| `tariffs.components.Levy._priced` (validator) | 3 |
| `tariffs.components.QuantityCharge._valid` (validator) | 1 |
| `tariffs.components.SeasonDates._real_days` (validator) | 2 |
| `tariffs.components.SeasonalEnergy._a_calendar_covering_the_year_once` (validator) | 1 |
| `tariffs.components._PerPeriodRates._one_rate_per_season_and_period` (validator) | 4 |
| `tariffs.components._PerPeriodRates.rate_for` | 2 |
| `tariffs.components._check_blocks` | 12 |
| `tariffs.components._require_unit` | 2 |
| `tariffs.time_of_use.HolidayTreatment._consistent` (validator) | 3 |
| `tariffs.time_of_use.HolidayTreatment.day_type` | 1 |
| `tariffs.time_of_use.ListedHoliday._weekend_treatment` (validator) | 1 |
| `tariffs.time_of_use.TimeRange._not_empty` (validator) | 4 |
| `tariffs.time_of_use.TouCalendar._complete` (validator) | 2 |
| `tariffs.time_of_use.TouCalendar.require_defined` | 1 |
| `tariffs.time_of_use.TouCalendar.schedule_for` | 2 |
| `tariffs.time_of_use.TouCalendar.season_for` | 2 |
| `tariffs.version.TariffVersion._check_calendar` | 1 |
| `tariffs.version.TariffVersion._check_export_credit` | 4 |
| `tariffs.version.TariffVersion._check_free_basic_allocation` | 15 |
| `tariffs.version.TariffVersion._check_holiday_coverage` | 2 |
| `tariffs.version.TariffVersion._check_time_of_use_rates` | 2 |
| `tariffs.version.TariffVersion._valid` (validator) | 8 |

<details><summary>All 272 names</summary>

- `billing.consumption.x__lifted_IntervalReadings__a_grid_without_gaps__mutmut_15`
- `billing.consumption.x__lifted_IntervalReadings__a_grid_without_gaps__mutmut_34`
- `billing.consumption.x__lifted_IntervalReadings__a_grid_without_gaps__mutmut_50`
- `billing.consumption.x__lifted_IntervalReadings__a_grid_without_gaps__mutmut_66`
- `billing.consumption.x__lifted_TimeOfUseBuckets__exported_only_where_used__mutmut_3`
- `billing.consumption.x__lifted_TimeOfUseBuckets__exported_only_where_used__mutmut_4`
- `billing.consumption.x__lifted_TimeOfUseBuckets__exported_only_where_used__mutmut_5`
- `billing.consumption.x__lifted_TimeOfUseBuckets__exported_only_where_used__mutmut_6`
- `billing.consumption.x_require_period_total__mutmut_2`
- `billing.consumption.x_require_period_total__mutmut_3`
- `billing.engine.x__calendar_season__mutmut_16`
- `billing.engine.x__calendar_season__mutmut_18`
- `billing.engine.x__calendar_season__mutmut_19`
- `billing.engine.x__check_calculable__mutmut_10`
- `billing.engine.x__check_calculable__mutmut_20`
- `billing.engine.x__check_calculable__mutmut_21`
- `billing.engine.x__check_calculable__mutmut_22`
- `billing.engine.x__check_calculable__mutmut_23`
- `billing.engine.x__check_calculable__mutmut_24`
- `billing.engine.x__check_calculable__mutmut_25`
- `billing.engine.x__check_calculable__mutmut_26`
- `billing.engine.x__check_calculable__mutmut_27`
- `billing.engine.x__check_calculable__mutmut_7`
- `billing.engine.x__check_calculable__mutmut_8`
- `billing.engine.x__check_calculable__mutmut_9`
- `billing.engine.x__check_eligibility__mutmut_10`
- `billing.engine.x__check_eligibility__mutmut_11`
- `billing.engine.x__check_eligibility__mutmut_12`
- `billing.engine.x__check_eligibility__mutmut_13`
- `billing.engine.x__check_eligibility__mutmut_14`
- `billing.engine.x__check_eligibility__mutmut_15`
- `billing.engine.x__check_eligibility__mutmut_16`
- `billing.engine.x__check_eligibility__mutmut_3`
- `billing.engine.x__check_eligibility__mutmut_4`
- `billing.engine.x__check_eligibility__mutmut_5`
- `billing.engine.x__check_eligibility__mutmut_6`
- `billing.engine.x__seasons__mutmut_12`
- `billing.engine.x__seasons__mutmut_13`
- `billing.engine.x__seasons__mutmut_14`
- `billing.engine.x__seasons__mutmut_15`
- `billing.engine.x__time_of_use__mutmut_10`
- `billing.engine.x__time_of_use__mutmut_11`
- `billing.engine.x__time_of_use__mutmut_22`
- `billing.engine.x__time_of_use__mutmut_24`
- `billing.engine.x__time_of_use__mutmut_25`
- `billing.engine.x__time_of_use__mutmut_36`
- `billing.engine.x__time_of_use__mutmut_50`
- `billing.engine.x__time_of_use__mutmut_51`
- `billing.engine.x__time_of_use__mutmut_52`
- `billing.engine.x__time_of_use__mutmut_53`
- `billing.engine.x__time_of_use__mutmut_7`
- `billing.engine.x__time_of_use__mutmut_8`
- `billing.engine.x__time_of_use__mutmut_9`
- `billing.engine.x__warnings__mutmut_10`
- `billing.engine.x__warnings__mutmut_11`
- `billing.engine.x__warnings__mutmut_12`
- `billing.engine.x__warnings__mutmut_13`
- `billing.engine.x__warnings__mutmut_19`
- `billing.engine.x__warnings__mutmut_20`
- `billing.engine.x__warnings__mutmut_21`
- `billing.engine.x__warnings__mutmut_22`
- `billing.engine.x__warnings__mutmut_23`
- `billing.engine.x__warnings__mutmut_24`
- `billing.engine.x__warnings__mutmut_25`
- `billing.engine.x__warnings__mutmut_33`
- `billing.engine.x__warnings__mutmut_34`
- `billing.engine.x__warnings__mutmut_41`
- `billing.engine.x__warnings__mutmut_42`
- `billing.engine.x__warnings__mutmut_9`
- `billing.engine.x__words__mutmut_5`
- `billing.engine.x__words__mutmut_6`
- `billing.engine.x_check_price_basis__mutmut_2`
- `billing.engine.x_check_price_basis__mutmut_3`
- `billing.engine.x_check_price_basis__mutmut_4`
- `billing.engine.x_check_price_basis__mutmut_5`
- `billing.engine.x_check_price_basis__mutmut_6`
- `billing.engine.x_price_part__mutmut_93`
- `billing.engine.x_price_part__mutmut_95`
- `billing.engine.x_price_part__mutmut_96`
- `billing.engine.x_read_consumption__mutmut_12`
- `billing.engine.x_read_consumption__mutmut_15`
- `billing.engine.x_read_consumption__mutmut_16`
- `billing.engine.x_read_consumption__mutmut_27`
- `billing.engine.x_read_consumption__mutmut_28`
- `billing.engine.x_read_consumption__mutmut_35`
- `billing.engine.x_read_consumption__mutmut_36`
- `billing.engine.x_read_consumption__mutmut_4`
- `billing.engine.x_read_consumption__mutmut_46`
- `billing.engine.x_read_consumption__mutmut_5`
- `billing.intervals.x_classify__mutmut_7`
- `billing.intervals.x_classify__mutmut_8`
- `billing.prepaid.x__check__mutmut_10`
- `billing.prepaid.x__check__mutmut_15`
- `billing.prepaid.x__check__mutmut_22`
- `billing.prepaid.x__check__mutmut_23`
- `billing.prepaid.x__check__mutmut_24`
- `billing.prepaid.x__check__mutmut_25`
- `billing.prepaid.x__check__mutmut_26`
- `billing.prepaid.x__check__mutmut_27`
- `billing.prepaid.x__check__mutmut_28`
- `billing.prepaid.x__check__mutmut_29`
- `billing.prepaid.x__check__mutmut_3`
- `billing.prepaid.x__check__mutmut_30`
- `billing.prepaid.x__check__mutmut_31`
- `billing.prepaid.x__check__mutmut_32`
- `billing.prepaid.x__check__mutmut_4`
- `billing.prepaid.x__check__mutmut_5`
- `billing.prepaid.x__check__mutmut_6`
- `billing.prepaid.x__check_purchase__mutmut_12`
- `billing.prepaid.x__check_purchase__mutmut_13`
- `billing.prepaid.x__check_purchase__mutmut_14`
- `billing.prepaid.x__check_purchase__mutmut_15`
- `billing.prepaid.x__check_purchase__mutmut_16`
- `billing.prepaid.x__check_purchase__mutmut_3`
- `billing.prepaid.x__check_purchase__mutmut_4`
- `billing.prepaid.x__check_purchase__mutmut_5`
- `billing.prepaid.x__check_purchase__mutmut_6`
- `billing.prepaid.x__check_whole_steps__mutmut_5`
- `billing.prepaid.x__check_whole_steps__mutmut_7`
- `billing.prepaid.x__fixed_charges__mutmut_34`
- `billing.prepaid.x__fixed_charges__mutmut_35`
- `billing.prepaid.x__fixed_charges__mutmut_36`
- `billing.prepaid.x__fixed_charges__mutmut_37`
- `billing.prepaid.x__fixed_charges__mutmut_38`
- `billing.prepaid.x__fixed_charges__mutmut_39`
- `billing.prepaid.x__warnings__mutmut_12`
- `billing.prepaid.x__warnings__mutmut_13`
- `billing.prepaid.x__warnings__mutmut_14`
- `billing.prepaid.x__warnings__mutmut_15`
- `billing.prepaid.x__warnings__mutmut_26`
- `billing.prepaid.x__warnings__mutmut_27`
- `billing.prepaid.x__warnings__mutmut_28`
- `billing.prepaid.x__warnings__mutmut_29`
- `billing.prepaid.x__warnings__mutmut_36`
- `billing.prepaid.x__warnings__mutmut_37`
- `billing.prepaid.x_calculate_month__mutmut_10`
- `billing.prepaid.x_calculate_month__mutmut_11`
- `billing.prepaid.x_calculate_month__mutmut_14`
- `billing.prepaid.x_calculate_month__mutmut_15`
- `billing.prepaid.x_calculate_month__mutmut_16`
- `billing.prepaid.x_calculate_month__mutmut_17`
- `billing.prepaid.x_calculate_month__mutmut_8`
- `billing.prepaid.x_calculate_month__mutmut_9`
- `billing.prepaid.x_calculate_purchase__mutmut_36`
- `billing.prepaid.x_calculate_purchase__mutmut_37`
- `billing.prepaid.xǁ_Walkǁfinish__mutmut_10`
- `billing.prepaid.xǁ_Walkǁfinish__mutmut_6`
- `billing.prepaid.xǁ_Walkǁfinish__mutmut_7`
- `billing.prepaid.xǁ_Walkǁfinish__mutmut_8`
- `billing.prepaid.xǁ_Walkǁfinish__mutmut_9`
- `billing.splitting.x__check_each_season_has_the_periods__mutmut_15`
- `billing.splitting.x__check_each_season_has_the_periods__mutmut_16`
- `billing.splitting.x__check_each_season_has_the_periods__mutmut_17`
- `billing.splitting.x__check_versions__mutmut_10`
- `billing.splitting.x__check_versions__mutmut_11`
- `billing.splitting.x__check_versions__mutmut_12`
- `billing.splitting.x__check_versions__mutmut_2`
- `billing.splitting.x__check_versions__mutmut_24`
- `billing.splitting.x__check_versions__mutmut_25`
- `billing.splitting.x__check_versions__mutmut_26`
- `billing.splitting.x__check_versions__mutmut_27`
- `billing.splitting.x__check_versions__mutmut_3`
- `billing.splitting.x__check_versions__mutmut_4`
- `billing.splitting.x__check_versions__mutmut_5`
- `billing.splitting.x__check_versions__mutmut_9`
- `billing.splitting.x__refuse_exports_over_parts__mutmut_3`
- `billing.splitting.x__refuse_exports_over_parts__mutmut_6`
- `billing.splitting.x__refuse_exports_over_parts__mutmut_8`
- `billing.splitting.x__refuse_exports_over_parts__mutmut_9`
- `billing.splitting.x__warnings__mutmut_10`
- `billing.splitting.x__warnings__mutmut_16`
- `billing.splitting.x__warnings__mutmut_17`
- `billing.splitting.x__warnings__mutmut_24`
- `billing.splitting.x__warnings__mutmut_25`
- `billing.splitting.x__warnings__mutmut_26`
- `billing.splitting.x__warnings__mutmut_27`
- `billing.splitting.x__warnings__mutmut_28`
- `billing.splitting.x__warnings__mutmut_29`
- `billing.splitting.x__warnings__mutmut_30`
- `billing.splitting.x__warnings__mutmut_8`
- `billing.splitting.x_calculate_period__mutmut_28`
- `billing.splitting.x_calculate_period__mutmut_29`
- `billing.splitting.x_calculate_period__mutmut_30`
- `tariffs.components.x__check_blocks__mutmut_11`
- `tariffs.components.x__check_blocks__mutmut_12`
- `tariffs.components.x__check_blocks__mutmut_13`
- `tariffs.components.x__check_blocks__mutmut_14`
- `tariffs.components.x__check_blocks__mutmut_16`
- `tariffs.components.x__check_blocks__mutmut_17`
- `tariffs.components.x__check_blocks__mutmut_18`
- `tariffs.components.x__check_blocks__mutmut_19`
- `tariffs.components.x__check_blocks__mutmut_3`
- `tariffs.components.x__check_blocks__mutmut_4`
- `tariffs.components.x__check_blocks__mutmut_5`
- `tariffs.components.x__check_blocks__mutmut_6`
- `tariffs.components.x__lifted_Block__per_kwh__mutmut_3`
- `tariffs.components.x__lifted_Block__per_kwh__mutmut_7`
- `tariffs.components.x__lifted_Block__per_kwh__mutmut_8`
- `tariffs.components.x__lifted_FixedCharge__per_day_or_month__mutmut_4`
- `tariffs.components.x__lifted_FixedCharge__per_day_or_month__mutmut_8`
- `tariffs.components.x__lifted_FixedCharge__per_day_or_month__mutmut_9`
- `tariffs.components.x__lifted_FlatEnergy__per_kwh__mutmut_3`
- `tariffs.components.x__lifted_FlatEnergy__per_kwh__mutmut_7`
- `tariffs.components.x__lifted_FlatEnergy__per_kwh__mutmut_8`
- `tariffs.components.x__lifted_FreeBasicAllocation__positive__mutmut_3`
- `tariffs.components.x__lifted_FreeBasicAllocation__positive__mutmut_4`
- `tariffs.components.x__lifted_FreeBasicAllocation__positive__mutmut_5`
- `tariffs.components.x__lifted_FreeBasicAllocation__positive__mutmut_6`
- `tariffs.components.x__lifted_FreeBasicAllocation__positive__mutmut_7`
- `tariffs.components.x__lifted_Levy__priced__mutmut_4`
- `tariffs.components.x__lifted_Levy__priced__mutmut_8`
- `tariffs.components.x__lifted_Levy__priced__mutmut_9`
- `tariffs.components.x__lifted_QuantityCharge__valid__mutmut_13`
- `tariffs.components.x__lifted_SeasonDates__real_days__mutmut_7`
- `tariffs.components.x__lifted_SeasonDates__real_days__mutmut_8`
- `tariffs.components.x__lifted_SeasonalEnergy__a_calendar_covering_the_year_once__mutmut_4`
- `tariffs.components.x__lifted__PerPeriodRates__one_rate_per_season_and_period__mutmut_13`
- `tariffs.components.x__lifted__PerPeriodRates__one_rate_per_season_and_period__mutmut_14`
- `tariffs.components.x__lifted__PerPeriodRates__one_rate_per_season_and_period__mutmut_4`
- `tariffs.components.x__lifted__PerPeriodRates__one_rate_per_season_and_period__mutmut_9`
- `tariffs.components.x__require_unit__mutmut_4`
- `tariffs.components.x__require_unit__mutmut_5`
- `tariffs.components.xǁ_PerPeriodRatesǁrate_for__mutmut_7`
- `tariffs.components.xǁ_PerPeriodRatesǁrate_for__mutmut_8`
- `tariffs.time_of_use.x__lifted_HolidayTreatment__consistent__mutmut_16`
- `tariffs.time_of_use.x__lifted_HolidayTreatment__consistent__mutmut_24`
- `tariffs.time_of_use.x__lifted_HolidayTreatment__consistent__mutmut_7`
- `tariffs.time_of_use.x__lifted_ListedHoliday__weekend_treatment__mutmut_3`
- `tariffs.time_of_use.x__lifted_TimeRange__not_empty__mutmut_2`
- `tariffs.time_of_use.x__lifted_TimeRange__not_empty__mutmut_3`
- `tariffs.time_of_use.x__lifted_TimeRange__not_empty__mutmut_4`
- `tariffs.time_of_use.x__lifted_TimeRange__not_empty__mutmut_5`
- `tariffs.time_of_use.x__lifted_TouCalendar__complete__mutmut_11`
- `tariffs.time_of_use.x__lifted_TouCalendar__complete__mutmut_4`
- `tariffs.time_of_use.xǁHolidayTreatmentǁday_type__mutmut_11`
- `tariffs.time_of_use.xǁTouCalendarǁrequire_defined__mutmut_7`
- `tariffs.time_of_use.xǁTouCalendarǁschedule_for__mutmut_11`
- `tariffs.time_of_use.xǁTouCalendarǁschedule_for__mutmut_12`
- `tariffs.time_of_use.xǁTouCalendarǁseason_for__mutmut_7`
- `tariffs.time_of_use.xǁTouCalendarǁseason_for__mutmut_8`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_10`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_11`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_12`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_13`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_4`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_5`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_6`
- `tariffs.version.x__lifted_TariffVersion__valid__mutmut_7`
- `tariffs.version.xǁTariffVersionǁ_check_calendar__mutmut_6`
- `tariffs.version.xǁTariffVersionǁ_check_export_credit__mutmut_13`
- `tariffs.version.xǁTariffVersionǁ_check_export_credit__mutmut_19`
- `tariffs.version.xǁTariffVersionǁ_check_export_credit__mutmut_26`
- `tariffs.version.xǁTariffVersionǁ_check_export_credit__mutmut_6`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_12`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_13`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_14`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_15`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_16`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_17`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_19`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_20`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_21`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_22`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_23`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_4`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_5`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_6`
- `tariffs.version.xǁTariffVersionǁ_check_free_basic_allocation__mutmut_7`
- `tariffs.version.xǁTariffVersionǁ_check_holiday_coverage__mutmut_17`
- `tariffs.version.xǁTariffVersionǁ_check_holiday_coverage__mutmut_9`
- `tariffs.version.xǁTariffVersionǁ_check_time_of_use_rates__mutmut_11`
- `tariffs.version.xǁTariffVersionǁ_check_time_of_use_rates__mutmut_12`

</details>

### Equivalent (52)

These cannot change any result for any input the models accept. **30 are the P1 set:** the same changes as in `docs/quality/mutation-p1-15.md`, renumbered where the function changed. **22 are new in P4.**

**New in P4 (22):**

| Mutant | Change | Why it cannot change a result |
| --- | --- | --- |
| `consumption.IntervalReadings._a_grid_without_gaps` (validator) `_23` | `(hour * 60 + minute) % minutes` → `(hour * 60 - minute) % minutes` | the length divides 60, so `hour * 60` is a multiple of it, and both are 0 exactly when `minute` is a multiple of it |
| `time_of_use.DaySchedule._covers_the_day_once` (validator) `_9` | `start > expected` → `start >= expected` when naming "a gap" or "an overlap" | only reached when the two differ, so `>=` and `>` agree |
| `engine._calendar_season_9` | `len(seasons) > 1` → `>= 1` | called only for a version with a season-limited quantity charge, and a bill with a quantity charge covers one calendar month (`_check_calculable`, `calculate_period`). With one season, a period of at most 31 days never crosses a season (`_crosses_a_season` is true for one season only beyond 366 days) |
| `engine._time_of_use_41`, `_42` | which exports call `_check_export_cap` (`>= 0`, `> 1`) | the check returns for the only cap that exists; its other arms are unreachable |
| `engine._check_export_cap_3`, `_4`, `_5` | the unreachable `case None` and `assert_never` arms removed or changed | the version refuses a credit without a cap, and every member is handled |
| `engine._export_lines_31` | `used.get(period, Decimal(0))` → `Decimal(1)` | the default is read only for a period the calendar lacks, which has no export (exports only where use is given), so `min(0, 1)` is 0 as before |
| `engine.read_consumption_54`, `intervals.total_used_4`, `splitting.calculate_period_54`, `_118` | `sum(…, Decimal(0))` → `sum(…)` | each sum is over at least one Decimal (models with `min_length=1`; buckets keyed by the calendar's periods), and `0 + d` equals `Decimal(0) + d` in value and exponent |
| `splitting._check_each_season_has_the_periods_6` | `continue` → `break` | only in the `calendar is None` branch, which `read_consumption` makes unreachable (`pragma: no cover`) |
| `time_of_use.HolidayTreatment.day_type_4`, `_17` | `coverage` and `unlisted` read without the `None` check | only reached under the listed rule, whose validator requires both |
| `time_of_use.HolidayTreatment.day_type_20`, `_21`, `_23` | unreachable `case None` and `assert_never` arms | the validator requires the rule, and every member is handled |
| `time_of_use.TouCalendar.season_for_4`, `schedule_for_8`, `components._PerPeriodRates.rate_for_4` | `next(…, None)` → `next(…)` | a `StopIteration` instead of the explicit error, on a path the validators make unreachable: the seasons cover the year once; there is one schedule per season and day type; there is a rate for every season and period the calendar uses |

**From P1 (30), unchanged in kind** (each explained in `docs/quality/mutation-p1-15.md`; P1's numbers in brackets where they moved):
- `consumption._no_negative_zero_2`;
- `engine._blocks_56`;
- `engine._apply_vat_18`, `_21`, `_22`, `_29`, `_32`, `_33`;
- `prepaid.calculate_purchase_20`, `_21`;
- `prepaid.calculate_month_47`;
- `prepaid._Walk._rounded_2`;
- `prepaid._sources_22`, `_25`;
- `splitting.calculate_period_153`, `_158`, `_159` (P1's `_46`, `_49`, `_50`: the same `zip(…, strict=True)`, now over four lists of the same length);
- `splitting._split_8`, `_9`, `_39`, `_40` (`_25`, `_26`);
- `splitting._month_starts_23`;
- `splitting._season_starts_21`, `_30`, `_31` (`_22`, `_31`, `_32`);
- `splitting._shares_3`, `_12`;
- `splitting._shares_by_days_7`;
- `splitting._month_fraction_9`, `_22`.

### Accepted, contrived (4)

These are **not** equivalent. A test could tell each from the original, but only with an input no tariff has. In each such input, the original or the mutant refuses where the other prices; neither prices wrongly. They are accepted rather than pinned by tests, because a test would fix behaviour for inputs that have no meaning.

| Mutant | Change | The input that tells them apart |
| --- | --- | --- |
| `engine._crosses_a_season_1` | `days > 366` → `>= 366` | A calendar whose one season is 29 February alone (the models accept it), and a 366-day period with no 29 February: the original prices it, the mutant refuses it as crossing a season |
| `components.SeasonalEnergy.season_for_5`, `_6` | `days >= 366` → `> 366`, `>= 367` | The same kind of calendar on a seasonal component, and a 367-day period with no 29 February: the original refuses it as crossing (its shortcut), the mutant prices it in the other season |
| `splitting.calculate_period_74` | the up-front season check also with one season (`>= 1`) | Two versions whose calendars share a season name, one lacking a period in that season (while still defining it in another season, so `require_defined` accepts the consumption), with a pro-rating step coarse enough (for example 0.01) that the part's share of that period rounds to exactly 0: the original prices the part, the mutant refuses it with `UndefinedPeriodError` (found by the code review; built from the code, not run) |

**The first two show a limitation of the original, recorded here.** For a season of 29 February alone, the "more than 366 days always crosses" shortcuts (`_crosses_a_season`, `SeasonalEnergy.season_for`) refuse some long periods that in fact stay in one season. They fail closed. No tariff has such a season.

## What mutation testing does not cover here

- **Message wording**, as above.
- **The lifted run changes the code under test** (bodies moved, not altered). That the domain tests pass unchanged on it shows the move kept behaviour. Its mutant names (`x__lifted_…`) exist only in that copy.

## How to re-run

`uv run mutmut run`, then `uv run mutmut results`, in a clone outside the repository folder (`git archive HEAD | tar -x -C <folder>`, then `UV_PROJECT_ENVIRONMENT=<folder>/.venv uv sync --frozen`), so `mutants/` is not made in the repository folder. A full run takes about five minutes here. For the lifted run, first apply this script to the clone's `billing/consumption.py`, `tariffs/time_of_use.py`, `tariffs/components.py` and `tariffs/version.py`:

<details><summary>lift.py (scratch only, not committed as a tool)</summary>

```python
"""Move each decorated method's body into a plain module-level function
(`_lifted_<Class>_<name>`), so mutmut 3, which skips decorated functions, mutates it.
The decorated method just calls the lifted function."""
import ast
import sys
import textwrap

for path in sys.argv[1:]:
    src = open(path).read()
    lines = src.splitlines(keepends=True)
    edits, lifted = [], []
    for cls in ast.parse(src).body:
        if not isinstance(cls, ast.ClassDef):
            continue
        for fn in cls.body:
            if not (isinstance(fn, ast.FunctionDef) and fn.decorator_list):
                continue
            args = [a.arg for a in fn.args.args]
            new = f"_lifted_{cls.name}_{fn.name}"
            first = fn.body[0]
            start = first.lineno - 1
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                start = fn.body[1].lineno - 1 if len(fn.body) > 1 else first.end_lineno
            body = "".join(lines[start : fn.end_lineno])
            indent = " " * first.col_offset
            edits.append((start, fn.end_lineno, [f"{indent}return {new}({', '.join(args)})\n"]))
            lifted.append(
                f"\n\ndef {new}({', '.join(args)}):\n"
                + textwrap.indent(textwrap.dedent(body), "    ")
            )
    for start, end, repl in sorted(edits, reverse=True):
        lines[start:end] = repl
    open(path, "w").write("".join(lines) + "".join(lifted))
```

</details>

Results are cached by source: after changing only tests, re-run named mutants with `uv run mutmut run <names>`.
