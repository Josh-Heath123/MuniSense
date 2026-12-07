# Where `uv run poe check`'s time goes (W31, E62)

_Measured on 2026-12-07 on `main` at `e3609de`, from WSL2 Ubuntu 24.04 (20 cores) on the repository folder on `/mnt/c`. Nothing else was running (load average 0.3 to 0.4). This is a report only: nothing was changed and no dependency added._

## Summary

- **`poe check` takes 29.0 s** (median of five runs: 32.2, 31.3, 29.0, 28.3, 28.5 s). That is under the 35 s limit (E62). Three earlier runs the same day took 33.4, 29.9 and 32.8 s while a reviewer agent may still have been running, so they are left out.
- **pytest is about 90% of it**, roughly 26 s. Ruff and mypy together take about 2 s.
- **Within pytest, about 11 s is collection, before any test runs.** About 8 s of that (an estimate: measured under the profiler, whose total was 12 s) goes on `stat` and `lstat` calls on `/mnt/c`, each costing about 0.6 to 1 ms.
- **The tests themselves take 8.8 s** in total (sum of every `call` duration, 1,191 tests). No single test takes more than 0.51 s.

## Each step

Each step was run on its own three times, through `uv run`, in seconds:

| Step (`poe check` order) | Runs | Typical |
| --- | --- | --- |
| `ruff format --check` | 0.30, 0.31, 0.35 | 0.3 |
| `ruff check` | 0.30, 0.34, 0.33 | 0.3 |
| `mypy` (warm cache, off `/mnt/c` since W19) | 1.40, 1.55, 1.65 | 1.5 |
| `pytest -q -m 'not slow and not db' --no-cov` | 26.08, 25.89, 26.14 | 26.0 |
| of which: the same with `--co` (start-up and collection only) | 10.70, 11.55, 10.78 | 10.8 |
| `uv run true` (uv's own overhead) | 0.02, 0.02, 0.02 | 0.0 |

The steps add up to about 28 s; poe itself adds the rest.

## pytest in three parts

| Part | Time | How measured |
| --- | --- | --- |
| Start-up and collection | about 11 s | `--co` wall time; cProfile of the same, 12.0 s under the profiler |
| Test calls | 8.8 s | sum of `--durations=0` `call` times. By folder: `tests/unit/data` 2.9 s, `tests/property/domain` 1.9 s, `tests/unit/domain` 1.5 s, `tests/unit/ingestion` 0.7 s, `tests/unit/persistence` 0.5 s, the rest under 0.5 s each |
| Everything else | about 6 s | the remainder of the 25.7 s run: per-test hooks, Hypothesis's per-test bookkeeping and reporting. Not broken down further |

## Collection in detail

`python -X importtime` over collection (`pytest --co`) records **640 modules imported in 1.45 s** of self time. So imports, as importtime counts them, are not where collection goes. Of that 1.45 s, 0.95 s is `munisense`, almost all reached through `tests/support/database.py`, which imports `munisense.persistence` and SQLAlchemy. The rest is SQLAlchemy 0.11 s, `tests/support` 0.05 s, Alembic 0.03 s and pytest 0.03 s.

cProfile of the same collection (standard library, `python -m cProfile -m pytest --co ...`) shows where the time does go. These are cumulative times and they overlap:

| Function | Cumulative | Calls | What it is |
| --- | --- | --- | --- |
| `pytest_collection` | 11.4 s | 1 | all of collection |
| assertion rewriting `exec_module` | 4.3 s | 146 | importing each test module, plus what it imports |
| Hypothesis `_get_local_constants` | 3.0 s | 1 | Hypothesis's pytest plugin (`pytest_collection_modifyitems`) scans local source files for constants; nearly all of it is `pathlib` `resolve` and `stat` |
| `importlib` `_find_and_load` | 2.7 s | 817 | finding modules on `sys.path` |
| `pathlib` `resolve` | 2.6 s | 470 | path resolution, mostly from the Hypothesis scan and pytest's `import_path` |
| `_loadconftestmodules` | 2.1 s | 35 | loading conftests, which import the support modules |
| `_in_venv` | 0.6 s | 134 | pytest's check of each collected directory |
| `shutil.which` | 0.3 s | 2 | called when pypdf is imported (`pypdf/_configuration.py`, `pypdf/filters.py`) |

By self time, the top three are system calls:

| Call | Count | Self time | Each |
| --- | --- | --- | --- |
| `posix.stat` | 5,056 | 5.4 s | about 1.07 ms |
| `posix.lstat` | 4,412 | 2.6 s | about 0.59 ms |
| `io.open` | 790 | 0.6 s | about 0.7 ms |

Also in the same profile: 146 `posix.mkdir` calls (0.18 s), one per test module, presumably assertion rewriting's `__pycache__` on `/mnt/c`, which W19 did not move.

So **about 8 of the 12 profiled seconds are file-metadata calls on `/mnt/c`**. On a Linux filesystem these would normally take microseconds (not measured here). This is the per-file cost of working on the Windows drive, which B4 accepted ("stay on `/mnt/c`"). W19 already moved the caches off it.

## What could be done (for the owner and the architect; nothing is proposed for now)

None of these is being done. They are listed so that any future raise of the limit is weighed against them.

1. **Move the working copy to the WSL filesystem.** This would remove most of the ~8 s of `stat` cost. It reverses B4 and D6 (the repository at `C:\MuniSense\MuniSense`), so it is the owner's decision. Not measured.
2. **Hypothesis's local-constants scan (3.0 s).** I have not checked whether Hypothesis 6.170.14 offers a supported way to switch it off or narrow it, or what that would cost in test strength. A finding for a later look, not a proposal.
3. **Import only what a test needs.** `tests/support/database.py` brings `munisense.persistence`, SQLAlchemy and Alembic into collection, even though `poe check` deselects the `db` tests. It costs about 1 s of import time plus its share of the `stat` calls. Restructuring test support is ordinary refactoring that Claude Code may decide, but it is not worth doing for 1 s while the limit holds.
4. **No new dependency** (E62): pytest-xdist and the like are out of scope.

## Commands

```sh
/usr/bin/time -f %e uv run poe check                      # five times
uv run python -X importtime -m pytest -q -m 'not slow and not db' --no-cov --co -p no:cacheprovider 2>&1 >/dev/null \
  | awk -F'|' '/import time:/ && $1 ~ /[0-9]/ {gsub(/[^0-9]/,"",$1); s+=$1; n++} END {print n, s/1e6}'
uv run python -m cProfile -o /tmp/collect.prof -m pytest -q -m 'not slow and not db' --no-cov --co -p no:cacheprovider
uv run pytest -q -m 'not slow and not db' --no-cov --durations=0 --durations-min=0
```

With `-p no:cacheprovider`, pytest exits with status 4 under both profiling commands although collection completes ("1191/1502 tests collected"); probably `--strict-config` meeting the `cache_dir` key once the cache plugin is off (not confirmed). The profile was written outside the repository (the session's scratch folder; `/tmp` above) and is not committed. An independent review re-ran the collection timing, the importtime and cProfile collection profiles (printed to stdout) and the `--durations` run, but not `poe check` itself or the per-step timings: the call counts matched exactly (640 modules; 5,056 `stat`, 4,412 `lstat`, 790 `open`), and the times were within run-to-run variation (for example `stat` 6.1 s, test calls 9.3 s).
