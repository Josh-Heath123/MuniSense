# Mutation testing: `domain.billing` and the time-of-use code (P4-15)

Run on 2026-12-07 with mutmut 3.8.1, as E61 asks at the P4 gate: the engine changed in P4, so mutation testing is re-run over `domain.billing` **and** the new time-of-use code. That code is:
- the calendar and holiday treatment, in `domain/tariffs/time_of_use.py`, and the calendar's season-coverage check, `check_covers_the_year_once` (written in P4-5, in `domain/tariffs/components.py`, shared with `SeasonalEnergy`);
- interval classification, in `domain/billing/intervals.py`, with the readings model in `domain/billing/consumption.py`.

`domain/tariffs/tou_period.py` holds only the `TouPeriod` enum, so it has nothing to mutate. Each mutant is tested against the same tests as at P1 (`tests/unit/domain/`, `tests/property/domain/`, `tests/unit/data/`; configuration in `pyproject.toml`, `[tool.mutmut]`).

## How it was run

- **On copies of `main` outside the repository folder**: `git archive 175ff30` unpacked into the session's scratch folder, with its own virtual environment (`uv sync --frozen`). So no `mutants/` folder was made in the repository folder (E62, E64).
- **Did mutmut write caches?** This was the open question from the P2 gate. mutmut wrote only `mutants/` (its working copy) in the clone. No `.hypothesis/`, `.pytest_cache/`, `.mypy_cache/` or `.ruff_cache/` appeared in it or in the repository folder.
- **Two runs:**
  - **Plain.** The repository's configuration, as `uv run mutmut run` would run it after this change. `only_mutate` now also names `time_of_use.py`.
  - **Lifted.** mutmut 3 does not mutate decorated functions (Pydantic validators and properties). Those are where the calendar checks that it covers the day and the year once, and where the readings check that they are on a grid without gaps. So in a second copy only, each decorated method's body was moved, unchanged, into a plain module-level function that the method calls (the script is below). mutmut then mutates those bodies too. The domain tests pass unchanged on that copy (826 passed). The repository's code is not changed. **The lifted run is the one reported as the score**, because it covers all the time-of-use logic.
- **Then** the survivors were reviewed one by one (below). New tests kill 13 of them, and every mutant that survived was re-run against the new tests (`mutmut run <names>`).
- **Last**, a clean third copy (lifted, with the new tests) also mutated `components.py`, to reach `check_covers_the_year_once`. It gave the same results for every other module, and all 30 of that function's mutants were killed. The rest of `components.py` is P1 code outside this gate's scope; its 19 survivors there are not reviewed here. The repository's configuration does not name `components.py`, so a plain run does not mutate it.

## Scores

Lifted run (all functions, validators included), after the new tests:

| Module | Mutants | Killed | Survived | of which message text | of which equivalent | **Score** |
| --- | --- | --- | --- | --- | --- | --- |
| `billing.consumption` (readings and buckets models) | 94 | 82 | 12 | 10 | 2 | **87.2%** |
| `billing.engine` | 1,083 | 988 | 95 | 79 | 16 | **91.2%** |
| `billing.errors` | 2 | 2 | 0 | 0 | 0 | **100.0%** |
| `billing.intervals` (interval classification) | 123 | 120 | 3 | 2 | 1 | **97.6%** |
| `billing.prepaid` | 571 | 506 | 65 | 59 | 6 | **88.6%** |
| `billing.splitting` | 518 | 465 | 53 | 33 | 20 | **89.8%** |
| `tariffs.time_of_use` (calendar, holidays) | 149 | 125 | 24 | 16 | 8 | **83.9%** |
| `tariffs.components.check_covers_the_year_once` (third run) | 30 | 30 | 0 | 0 | 0 | **100.0%** |
| **All** | **2,570** | **2,318** | **252** | **199** | **53** | **90.2%** |

Score = killed / all mutants. No mutant timed out. The roadmap's target is at least 80% (P1). No surviving mutant changes a bill's value, a refusal's error type, or a line's description or sources (see the classification below).

Plain run (the repository's configuration; decorated functions not mutated), after the new tests: 2,379 mutants, 2,147 killed, 232 survived, **90.2%**.
- `tariffs.time_of_use`: 69 mutants, 81.2%.
- `billing.consumption`: 13 mutants, 76.9%.
- Every other module as above.

| | P1 gate | P2 gate | P4 gate (plain) | P4 gate (lifted) |
| --- | --- | --- | --- | --- |
| Scope | `domain.billing` | `domain.billing` | + `time_of_use.py` | + decorated functions and the coverage check |
| Mutants | 1,530 | 1,530 | 2,379 | 2,570 |
| Killed | 1,380 (1 timed out) | 1,380 | 2,147 | 2,318 |
| Score | 90.2% | 90.2% | 90.2% | 90.2% |

Before the new tests: plain 2,134 of 2,379 killed (89.7%), with 245 survivors; lifted 2,275 of 2,540 (89.6%), with 265.

`billing.result` and `billing/__init__.py` have no functions mutmut mutates (models and exports only).

## Survivors that tests should catch: 13, now killed

| Mutant | Change | New test |
| --- | --- | --- |
| `intervals.x__table__mutmut_13` | the minute table starts one minute early (`MINUTES_IN_A_DAY - 3`), so minute 23:58 keeps "run to midnight" | `test_a_boundary_one_minute_from_midnight_is_found[23:59]` |
| `intervals.x__table__mutmut_14` | the table stops at minute 2 (`range(…, +1, -1)`), so minutes 00:00 and 00:01 keep "run to midnight" | `test_a_boundary_one_minute_from_midnight_is_found[00:01]` |
| `intervals.x__table__mutmut_28` | a run's last minute ends one minute late (`minute + 2`) | both of the above (a two-minute reading over a one-minute period) |
| `splitting.x_calculate_period__mutmut_48` | exports from readings refused even on one part (`len(parts) >= 1`) | `test_exports_from_a_month_of_readings_through_calculate_period_are_credited` |
| `splitting.x_calculate_period__mutmut_84` | exports of 1 kWh or less over two whole months accepted (`kwh > 1`) | `test_exports_over_more_than_one_calendar_month_are_refused` (0.5 kWh case) |
| `engine.x__quantity_lines__mutmut_37` | a pro-rated quantity line says "1 month" | `test_a_part_month_is_pro_rated_like_any_monthly_value` (description) |
| `engine.x__quantity_lines__mutmut_44` | a charge for every season gets the season label and sources when another charge is season-limited (`and` → `or`) | `test_only_the_season_limited_charge_names_its_season` |
| `engine.x__quantity_lines__mutmut_32`, `_33` | "off_peak" or "offXX-XXpeak" in a measured-periods description | `test_the_measured_periods_are_shown_on_the_line[periods1]` |
| `engine.x__time_of_use_lines__mutmut_47` | time-of-use energy lines lose their season sources | `test_energy_and_credit_lines_cite_their_season` |
| `engine.x__export_lines__mutmut_58` | credit lines lose their season sources | `test_energy_and_credit_lines_cite_their_season` |
| `engine.x__export_lines__mutmut_27`, `_29` | `min(exported, None)` for a period the calendar lacks: a `TypeError` | `test_a_credit_on_a_calendar_without_a_standard_period` |

## Every remaining survivor, reviewed

### Message text only (199)

These change only the text of an error or warning (or blank it), not which error is raised or which warning code is given. Tests assert error types and warning codes, which is what callers act on. The wording is for people. This is the same class as at P1 (120 then). Four of them (in `season_for` and `schedule_for`) are in `AssertionError` messages on paths the validators make unreachable.

| Function | Survivors |
| --- | --- |
| `consumption.IntervalReadings._a_grid_without_gaps` (validator) | 4 |
| `consumption.TimeOfUseBuckets._exported_only_where_used` (validator) | 4 |
| `consumption.require_period_total` | 2 |
| `engine._calendar_season` | 3 |
| `engine._check_calculable` | 12 |
| `engine._check_eligibility` | 11 |
| `engine._seasons` | 4 |
| `engine._time_of_use` | 13 |
| `engine._warnings` | 16 |
| `engine._words` (status names in warning texts) | 2 |
| `engine.check_price_basis` | 5 |
| `engine.price_part` | 3 |
| `engine.read_consumption` | 10 |
| `intervals.classify` | 2 |
| `prepaid._check` | 17 |
| `prepaid._check_purchase` | 9 |
| `prepaid._check_whole_steps` | 2 |
| `prepaid._fixed_charges` | 6 |
| `prepaid._warnings` | 10 |
| `prepaid.calculate_month` | 8 |
| `prepaid.calculate_purchase` | 2 |
| `prepaid._Walk.finish` | 5 |
| `splitting._check_each_season_has_the_periods` | 3 |
| `splitting._check_versions` | 12 |
| `splitting._refuse_exports_over_parts` | 4 |
| `splitting._warnings` | 11 |
| `splitting.calculate_period` | 3 |
| `time_of_use.HolidayTreatment._consistent` (validator) | 3 |
| `time_of_use.ListedHoliday._weekend_treatment` (validator) | 1 |
| `time_of_use.TimeRange._not_empty` (validator) | 4 |
| `time_of_use.TouCalendar._complete` (validator) | 2 |
| `time_of_use.HolidayTreatment.day_type` | 1 |
| `time_of_use.TouCalendar.require_defined` | 1 |
| `time_of_use.TouCalendar.schedule_for` | 2 |
| `time_of_use.TouCalendar.season_for` | 2 |

### Equivalent (53)

These cannot change any result: no test asserting values, error types or descriptions can tell them from the original. 27 are the P1 set (same changes, renumbered where the function changed). 26 are new in P4.

**New in P4 (26):**

| Mutant | Change | Why it cannot change a result |
| --- | --- | --- |
| `consumption._a_grid_without_gaps` (validator) `_23` | `(hour * 60 + minute) % minutes` → `(hour * 60 - minute) % minutes` | the length divides 60, so `hour * 60` is a multiple of it, and both are 0 exactly when `minute` is a multiple of it |
| `time_of_use.DaySchedule._covers_the_day_once` (validator) `_9` | `start > expected` → `start >= expected` when naming "a gap" or "an overlap" | only reached when the two differ, so `>=` and `>` agree |
| `engine._calendar_season_9` | `len(seasons) > 1` → `>= 1` | with one season no period can cross a season (`_crosses_a_season` is false); the only cost is up to 366 lookups |
| `engine._crosses_a_season_1` | `days > 366` → `>= 366` | a 366-day period holds every month-day of the year except possibly 29 February, so with two or more seasons it crosses one. The exception is a calendar with a season of 29 February alone, which no tariff has |
| `engine._time_of_use_41`, `_42` | which exports call `_check_export_cap` (`>= 0`, `> 1`) | the check returns for the only cap that exists; its other arms are unreachable |
| `engine._check_export_cap_3`, `_4`, `_5` | the unreachable `case None` and `assert_never` arms removed or changed | the version refuses a credit without a cap, and every member is handled |
| `engine._export_lines_31` | `used.get(period, Decimal(0))` → `Decimal(1)` | the default is read only for a period the calendar lacks, which has no export (exports only where use is given), so `min(0, 1)` is 0 as before |
| `engine.read_consumption_54`, `intervals.total_used_4`, `splitting.calculate_period_54`, `_118` | `sum(…, Decimal(0))` → `sum(…)` | each sum is over at least one Decimal (models with `min_length=1`; buckets keyed by the calendar's periods), and `0 + d` equals `Decimal(0) + d` in value and exponent |
| `splitting.calculate_period_74` | the up-front season check also for one season (`>= 1`) | with one season, a period that season lacks is refused anyway by `price_part` with the same `UndefinedPeriodError`; only the message differs |
| `splitting.calculate_period_153`, `_158`, `_159` | `zip(…, strict=True)` → `None`, omitted, `False` | four lists of the same length by construction |
| `splitting._check_each_season_has_the_periods_6` | `continue` → `break` | only in the `calendar is None` branch, which `read_consumption` makes unreachable (`pragma: no cover`) |
| `time_of_use.HolidayTreatment.day_type_4`, `_17` | `coverage` and `unlisted` read without the `None` check | only reached under the listed rule, whose validator requires both |
| `time_of_use.HolidayTreatment.day_type_20`, `_21`, `_23` | unreachable `case None` and `assert_never` arms | the validator requires the rule, and every member is handled |
| `time_of_use.TouCalendar.season_for_4`, `schedule_for_8` | `next(…, None)` → `next(…)` | a `StopIteration` instead of the explicit error, on a path the validators make unreachable (the seasons cover the year once; one schedule per season and day type) |

**From P1 (27), unchanged in kind** (see `docs/quality/mutation-p1-15.md` for each):
- `consumption._no_negative_zero_2`;
- `engine._blocks_56`;
- `engine._apply_vat_18`, `_21`, `_22`, `_29`, `_32`, `_33`;
- `prepaid.calculate_purchase_20`, `_21`;
- `prepaid.calculate_month_47`;
- `prepaid._Walk._rounded_2`;
- `prepaid._sources_22`, `_25`;
- `splitting._split_8`, `_9`, `_39`, `_40` (VAT-edge numbering moved from P1's `_25`, `_26`);
- `splitting._month_starts_23`;
- `splitting._season_starts_21`, `_30`, `_31` (P1's `_22`, `_31`, `_32`);
- `splitting._shares_3`, `_12`;
- `splitting._shares_by_days_7`;
- `splitting._month_fraction_9`, `_22`.

## What mutation testing does not cover here

- **The rest of `components.py`** (component models and their checks, mostly from P1) is not in this gate's scope. Only `check_covers_the_year_once` was mutated from it.
- **Message wording**, as above.
- **The lifted run changes the code under test** (bodies moved, not altered). That the domain tests pass unchanged on it shows the move kept behaviour, but the run's mutant names (`x__lifted_…`) exist only in that copy.

## How to re-run

`uv run mutmut run`, then `uv run mutmut results`, in a clone outside the repository folder (`git archive HEAD | tar -x -C <folder>`, then `UV_PROJECT_ENVIRONMENT=<folder>/.venv uv sync --frozen`), so `mutants/` is not made in the repository folder. A full run takes about four minutes here. For the lifted run, first apply this script to the clone's `consumption.py` and `time_of_use.py`; to reach the coverage check, also add `components.py` to `only_mutate` in the clone:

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
