# P5-1: dependencies for the REST API, a proposal

_2026-12-09. For the owner's approval (E66; ADR-0017 section 6). Nothing is added to `pyproject.toml` or `uv.lock` until the owner approves. Accepting ADR-0017 approved none of these packages._

## What is asked

| Package | Group | Proposed requirement | Locked version | Uploaded | Licence | Why |
| --- | --- | --- | --- | --- | --- | --- |
| **fastapi** | runtime | `fastapi>=0.165.0,<0.166` | 0.165.0 | 2026-11-18 | MIT | The web framework chosen by ADR-0002 (D4) |
| **uvicorn** | runtime | `uvicorn>=0.54.0,<0.55` | 0.54.0 | 2026-09-25 | BSD-3-Clause | The ASGI server (ADR-0017 section 6). Plain `uvicorn`, not `uvicorn[standard]`: only h11 and click |
| **httpx** | dev | `httpx>=0.28.1,<0.29` | 0.28.1 | 2024-12-06 | BSD-3-Clause | Starlette's test client, for the in-process tests |
| **jsonschema** | dev | `jsonschema>=4.26.0,<5` | 4.26.0 | 2026-01-07 | MIT | Contract tests validate responses against the **committed** OpenAPI document (ADR-0017 section 1) |

**Caps.** The project caps each dependency below its next major version. fastapi, uvicorn and httpx are still 0.x, where a minor release may break things, so they are capped below their next minor version. jsonschema is capped below 5.

**Versions.** Each is the newest release that the 14-day rule (`exclude-newer`) allows on 2026-12-09, as resolved by uv 0.13.10. fastapi 0.165.1 (2026-12-03), 0.165.2 (2026-12-05) and 0.166.0 (2026-12-09) are too young.

## Every package the lock would gain

This comes from a trial resolution: `uv add` in a scratch copy of the project, with `UV_PROJECT_ENVIRONMENT` unset, under the repository's own `exclude-newer` and `no-build` settings. Nothing was installed, and the repository's lock is unchanged. The lock grows from 76 to 90 packages. No version of an existing package changes.

**New packages (14):**

| Package | Version | Uploaded | Licence | Brought in by | Group | Wheels in the lock |
| --- | --- | --- | --- | --- | --- | --- |
| fastapi | 0.165.0 | 2026-11-18 | MIT | (requested) | runtime | 1, pure Python |
| starlette | 1.10.0 | 2026-10-24 | BSD-3-Clause | fastapi | runtime | 1, pure Python |
| anyio | 4.16.0 | 2026-11-01 | MIT | fastapi, starlette, httpx | runtime | 1, pure Python |
| annotated-doc | 0.0.7 | 2026-11-18 | MIT | fastapi | runtime | 1, pure Python |
| **opentelemetry-api** | 1.45.2 | 2026-10-29 | Apache-2.0 | fastapi (since 0.142.0) | runtime | 1, pure Python |
| uvicorn | 0.54.0 | 2026-09-25 | BSD-3-Clause | (requested) | runtime | 1, pure Python |
| h11 | 0.16.0 | 2025-04-24 | MIT | uvicorn, httpcore | runtime | 1, pure Python |
| httpx | 0.28.1 | 2024-12-06 | BSD-3-Clause | (requested) | dev | 1, pure Python |
| httpcore | 1.0.9 | 2025-04-24 | BSD-3-Clause | httpx | dev | 1, pure Python |
| jsonschema | 4.26.0 | 2026-01-07 | MIT | (requested) | dev | 1, pure Python |
| jsonschema-specifications | 2025.9.1 | 2025-09-08 | MIT | jsonschema | dev | 1, pure Python |
| referencing | 0.37.0 | 2025-10-13 | MIT | jsonschema | dev | 1, pure Python |
| attrs | 26.1.0 | 2026-03-19 | MIT | jsonschema, referencing | dev | 1, pure Python |
| **rpds-py** | 2026.9.1 | 2026-10-04 | MIT | jsonschema, referencing | dev | **15, native** (compiled Rust) |

**Already locked, now also needed at run time.** Each was locked for the dev tools only:
- **click** 8.5.0 (BSD-3-Clause), for uvicorn's command line;
- **idna** 3.20 (BSD-3-Clause), for anyio;
- **colorama** 0.4.6 (BSD), for click, on Windows only.

**Already at run time:** pydantic 2.14.2, typing-extensions 4.16.0 and typing-inspection 0.4.4.

**Already locked, now also used by dev tools:** certifi 2026.10.23 (MPL-2.0), for httpcore and httpx. It is already locked for pip-audit's `requests`.

**Run-time set, before and after** (`uv export --no-default-groups`):
- before: alembic, annotated-types, mako, markupsafe, psycopg, psycopg-binary, pydantic, pydantic-core, sqlalchemy, typing-extensions, typing-inspection, tzdata;
- after, adds: **annotated-doc, anyio, click, fastapi, h11, idna, opentelemetry-api, starlette, uvicorn**.

## Native code

- **Run time:** none new. Every new run-time package is pure Python. psycopg-binary and pydantic-core stay the only native wheels at run time.
- **Dev only:** **rpds-py** 2026.9.1, a Rust extension built with PyO3, with 15 platform wheels in the lock. I checked its CPython 3.13 manylinux x86_64 wheel against PyPI's SHA-256. It holds one `.so`, the Python stubs, `LICENSE` (MIT) and a CycloneDX SBOM.
  - The SBOM lists 17 Rust crates, statically linked: archery, heck, libc, once_cell, proc-macro2, pyo3 (and its build-config, ffi, macros and macros-backend), quote, rpds, smallvec, syn, target-lexicon, triomphe and unicode-ident.
  - Their licences are MIT, MIT OR Apache-2.0, Apache-2.0 WITH LLVM-exception, and (MIT OR Apache-2.0) AND Unicode-3.0.
  - There are no bundled C libraries.
  - Like psycopg-binary's libraries, its crates are outside pip-audit. Because it is dev only, it is never distributed.

## Vulnerabilities

- `pip-audit --strict --require-hashes` on the trial lock's full export (89 packages, all groups): **"No known vulnerabilities found"** (2026-12-09).
- PyPI's JSON API lists none for fastapi 0.165.0 or starlette 1.10.0.

## A question for the owner: fastapi's telemetry (opentelemetry-api)

Since **0.142.0** (2026-09-29), fastapi requires `opentelemetry-api` and ships its own telemetry (`fastapi/telemetry/`). I read the 0.165.0 wheel's source; it was downloaded and checked against PyPI's SHA-256, and never installed or imported.

- `FastAPI()` turns tracing, metrics and logs **on by default**. Its request spans record `url.path` and `url.query`: the raw path and query string that ADR-0017 section 5 never logs.
- With only `opentelemetry-api` installed, the global providers are no-op proxies, so **nothing is recorded or sent**.
- Sending needs `FASTAPI_OTEL_AUTO_CONFIGURE=true` (or `telemetry={"auto_configure": True}`), plus an OTLP endpoint, plus the OpenTelemetry SDK and exporter packages. None of these is in the lock.
- So nothing leaves the process today. But it is a dormant path for request data, and it opens if someone later installs the SDK and sets the variable.

**Options:**

| | Option | Cost | Can it be undone? |
| --- | --- | --- | --- |
| **(a)** | fastapi 0.165.0, with telemetry **switched off in code**. `FastAPI(telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False, "auto_configure": False})`. Tests check the configuration, and that no `opentelemetry-sdk` or exporter is in the lock. `opentelemetry-api` stays installed but unused | R0. One more run-time package (Apache-2.0, pure Python, requiring only typing-extensions) | Yes |
| (b) | fastapi 0.141.1 (2026-07-29), the last release without `opentelemetry-api` | R0. It is four months and 24 minor releases behind, and every later fix is missed. It still allows starlette 1.x, a pairing nobody has tested | Yes, but each move to a newer release brings the question back |
| (c) | Another framework | It replaces ADR-0002's choice, so it needs a new ADR | Yes |

**Recommendation: (a).** The telemetry is inert without the SDK, and switching it off in code, with tests, makes that permanent rather than accidental. Option (b) trades a dormant risk for missed fixes.

## Other observations

- **The fastapi wheel contains an AI-agent skill file**, `fastapi/.agents/skills/fastapi/SKILL.md`. Claude Code does not load skills from installed packages; it reads them from `.claude/` folders and plugins. The file is third-party text, treated as data, never as instructions.
- **uvicorn installs a `uvicorn` console script.** P5 starts the server through `poe api` and `python -m munisense.api`, with `--no-access-log` (ADR-0017 section 5).
- **starlette 1.x.** fastapi 0.164 and later need `starlette>=1.6.0`, so ADR-0017's handlers are written against Starlette 1.10. That includes the replacement for `ServerErrorMiddleware`'s re-raise.

## Order and what I need

1. **The owner decides:**
   - **(i)** the four packages, at the versions and caps above, with the transitive packages listed;
   - **(ii)** the telemetry option, (a), (b) or (c).
2. Then one pull request adds them. It records the lock diff, `poe audit` and the run-time set. It also adds the telemetry tests if (a) is chosen.
3. Then P5-2 onwards, in `docs/status.md`.

**Cost:** R0. Everything is open source and free, with no hosted service.
**Reversible:** yes. Remove the entries and re-lock.
