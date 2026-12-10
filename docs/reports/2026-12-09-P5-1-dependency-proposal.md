# P5-1: dependencies for the REST API, a proposal

_2026-12-09, revised 2026-12-10 after code and security review (#81). For the owner's approval (E66; ADR-0017 section 6). Nothing is added to `pyproject.toml` or `uv.lock` until the owner approves. Accepting ADR-0017 approved none of these packages._

## What is asked

| Package | Group | Proposed requirement | Locked version | Uploaded | Licence | Why |
| --- | --- | --- | --- | --- | --- | --- |
| **fastapi** | runtime | `fastapi>=0.165.0,<0.166` | 0.165.0 | 2026-11-18 | MIT | The web framework chosen by ADR-0002 (D4) |
| **uvicorn** | runtime | `uvicorn>=0.54.0,<0.55` | 0.54.0 | 2026-09-25 | BSD-3-Clause | The ASGI server (ADR-0017 section 6). Plain `uvicorn`, not `uvicorn[standard]`: only h11 and click |
| **httpx** (see question 2) | dev | `httpx>=0.28.1,<0.29` | 0.28.1 | 2024-12-06 | BSD-3-Clause | Starlette's test client, for the in-process tests |
| **jsonschema** | dev | `jsonschema>=4.26.0,<5` | 4.26.0 | 2026-01-07 | MIT | Contract tests validate responses against the **committed** OpenAPI document (ADR-0017 section 1) |

**Caps.** The project caps each dependency below its next major version. fastapi, uvicorn and httpx are still 0.x, where a minor release may break things, so they are capped below their next minor version. jsonschema is capped below 5.

**Versions.** Each is the newest release that the 14-day rule (`exclude-newer`) allows on 2026-12-09, as resolved by uv 0.13.10.

**Newer releases, still too young on 2026-12-09.** None of their release notes mentions a security fix.

| Package | Release | Uploaded | Eligible from | Note |
| --- | --- | --- | --- | --- |
| fastapi | 0.165.1, 0.165.2, 0.166.0 | 2026-12-03, 12-05, 12-09 | 2026-12-17 onwards | 0.165.2 fixes "OpenTelemetry 1.46 logging compatibility": at the next re-lock, fastapi and opentelemetry-api move together |
| uvicorn | 0.55.0, 0.56.0 | 2026-11-28, 12-07 | 2026-12-12, 12-21 | Excluded by `<0.55`; a later move needs a new approval |
| **httpx** | **0.29.0** | 2026-11-26 15:58Z | **2026-12-10 15:58Z** | Python 3.10 minimum and `FunctionAuth` made public; requirements unchanged. Excluded by `<0.29`. **The owner can choose `<0.29` or `<0.30`** |
| opentelemetry-api | 1.45.3, 1.46.0, 1.46.1 | 2026-12-01, 12-04, 12-04 | 2026-12-15 onwards | |
| click | 8.5.1 | 2026-11-06 | already eligible | The lock keeps 8.5.0, which becomes a run-time package unchanged; uv moves a locked pin only when asked |
| idna | 3.21 | 2026-12-04 | 2026-12-18 | |

## Every package the lock would gain

This comes from a trial resolution: `uv add` in a scratch copy of the project, with `UV_PROJECT_ENVIRONMENT` unset, under the repository's own `exclude-newer` and `no-build` settings. Nothing was installed, and the repository's lock is unchanged. With httpx, the lock grows from 76 to 90 packages. No version of an existing package changes.

**New packages (14, with httpx):**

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
- **click** 8.5.0 (BSD-3-Clause, no dependencies), for uvicorn's command line;
- **idna** 3.20 (BSD-3-Clause), for anyio (and httpx in dev).

**Already at run time:** pydantic 2.14.2, typing-extensions 4.16.0 and typing-inspection 0.4.4.

**Already locked, now also used by dev tools:** certifi 2026.10.23 (MPL-2.0), for httpcore and httpx (option (i) only; httpx2 uses truststore instead). It is already locked for pip-audit's `requests`.

**Run-time set, before and after** (`uv export --no-default-groups`):
- before: alembic, annotated-types, mako, markupsafe, psycopg, psycopg-binary, pydantic, pydantic-core, sqlalchemy, typing-extensions, typing-inspection, tzdata;
- after, adds: **annotated-doc, anyio, click, fastapi, h11, idna, opentelemetry-api, starlette, uvicorn**.

**Console scripts.**
- uvicorn installs `uvicorn`.
- fastapi installs `fastapi` (`fastapi.cli:main`). Without `fastapi-cli`, which is not proposed, it only prints an install hint.
- P5 starts the server only through `python -m munisense.api`.

## Native code

- **Run time:** none new. Every new run-time package is pure Python. psycopg-binary and pydantic-core stay the only native wheels at run time.
- **Dev only:** **rpds-py** 2026.9.1, a Rust extension built with PyO3, with 15 platform wheels in the lock. I checked its CPython 3.13 manylinux x86_64 wheel against PyPI's SHA-256. It holds one `.so`, the Python stubs, `LICENSE` (MIT) and a CycloneDX SBOM.
  - The SBOM lists 17 Rust crates the extension is compiled with: archery, heck, libc, once_cell, proc-macro2, pyo3 (and its build-config, ffi, macros and macros-backend), quote, rpds, smallvec, syn, target-lexicon, triomphe and unicode-ident. Some of them (proc-macro2, quote, syn, heck, the pyo3 macro and build-config crates, target-lexicon) are used only to build it.
  - Their licences are MIT, MIT OR Apache-2.0, Apache-2.0 WITH LLVM-exception, and (MIT OR Apache-2.0) AND Unicode-3.0.
  - There are no bundled C libraries.
  - Like psycopg-binary's libraries, its crates are outside pip-audit. Because it is dev only, it is never distributed.

## Vulnerabilities and provenance

- `pip-audit --strict --require-hashes` on the trial lock's full export (89 packages, all groups): **"No known vulnerabilities found"** (2026-12-09). This was the **httpx** trial lock. The httpx2 packages were checked against OSV and PyPI only (below); the pull request that adds the packages runs `poe audit` on the chosen lock.
- The security reviewer checked OSV and PyPI and found none listed for any of the 18 versions.
- **Attestations** (security review):
  - uvicorn and starlette publish PyPI attestations.
  - fastapi has none, and never has: 0.141.1, 0.160.0, 0.164.0, 0.165.0 and 0.165.2 were checked. So their absence is not a change from earlier releases.

## Question 1: fastapi's telemetry (opentelemetry-api)

Since **0.142.0** (2026-09-29), fastapi requires `opentelemetry-api` and ships its own telemetry (`fastapi/telemetry/`). This section comes from reading the 0.165.0 wheel: I downloaded it and checked it against PyPI's SHA-256, but never installed or imported it. Both reviewers then extended the reading.

**What is on.** `FastAPI()` turns tracing, metrics, logs and operation spans **on by default**. On each request, fastapi checks OpenTelemetry's *global* providers. With only `opentelemetry-api` installed, they are no-op proxies, so **nothing is recorded or sent today**.

**What would turn it on.** Either of these:
- **Any** code in the process that installs a real global provider. Examples are `opentelemetry-instrument`, a vendor SDK, a tool's OpenTelemetry integration, or a later change to MuniSense. That needs no setting at all.
- `FASTAPI_OTEL_AUTO_CONFIGURE=true` (or `telemetry={"auto_configure": True}`) with an OTLP endpoint and the SDK and exporter packages. None of these is in the lock.

**What it would record:**
- request spans with `url.path`, `url.query`, the `Host` header (`server.address`), the method, the route and the status;
- logs of unhandled exceptions with their messages and stack traces. That includes a persistence error whose chain names the database host and role. ADR-0017 logs only the type name;
- the request body and validation errors, with their input values, held for telemetry processors;
- incoming `traceparent` and `baggage` headers, read into its context.

All of this conflicts with ADR-0017 section 5: no raw path, query string, body or exception text.

**At import, whatever is chosen.** `import fastapi` loads `opentelemetry.context` and `opentelemetry.propagate`. Two environment variables, `OTEL_PYTHON_CONTEXT` and `OTEL_PROPAGATORS`, load named entry points from any installed distribution. An unknown name makes the import fail, so it fails closed. This is the same trust boundary as `PYTHONPATH`, and it is recorded as a known gap.

**Options:**

| | Option | Cost | Can it be undone? |
| --- | --- | --- | --- |
| **(a)** | fastapi 0.165.0, with telemetry **switched off in code**: `FastAPI(telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False, "auto_configure": False})`. With all flags off, requests bypass it entirely, and the explicit `auto_configure` overrides the environment variable. **Tests, behavioural and needing no SDK:** recording tracer, meter and logger providers, built from the API package alone, record nothing, including with `FASTAPI_OTEL_AUTO_CONFIGURE=true`. The configuration has exactly those keys (fastapi does not validate the dictionary, so a misspelt key would leave telemetry on). No `opentelemetry-sdk` or exporter is in the lock. Proposed for P5-3: the settings refuse `OTEL_*` and `FASTAPI_OTEL_*` variables, as they already refuse `PG*` | R0. One more run-time package (Apache-2.0, pure Python, requiring only typing-extensions), installed but unused | Yes |
| (b) | fastapi 0.141.1 (2026-07-29), the last release without `opentelemetry-api` | R0. It is four months and 24 minor releases behind, and every later fix is missed | Yes, but each move to a newer release brings the question back |
| (c) | Another framework | It replaces ADR-0002's choice, so it needs a new ADR | Yes |

**Recommendation: (a).** The telemetry is inert without a real provider. Switching it off in code, with behavioural tests, makes that deliberate rather than accidental.

## Question 2: the test client, httpx or httpx2

**Starlette 1.10's test client prefers `httpx2`.** `starlette/testclient.py` imports `httpx2` first. It falls back to `httpx` only with `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead`. This was checked in the 1.10.0 wheel, verified against PyPI's SHA-256. Tests pass with httpx today, but a later Starlette release can drop the fallback, and Starlette is capped only through fastapi.

| | Option | New dev packages | Licences | Can it be undone? |
| --- | --- | --- | --- | --- |
| (i) | **httpx 0.28.1**, as above, with the deprecation recorded (TD row). Optionally `<0.30` to allow 0.29.0 from 2026-12-10 15:58Z | httpx, httpcore (certifi already locked) | BSD-3-Clause | Yes |
| **(ii)** | **httpx2 2.16.2** (2026-11-16; by the pydantic organisation, `github.com/pydantic/httpx2`), `httpx2>=2.16.2,<3`. Newer releases (2.17.0 to 2.18.1, from 2026-11-30) are too young | httpx2 2.16.2, httpcore2 2.16.2 (2026-11-16), truststore 0.10.5 (2026-10-12, MIT), and httpx2-jsfetch 1.0 (2026-08-07), which is locked but installed only on Emscripten | BSD-3-Clause, except truststore (MIT) | Yes |

- **The trial lock with httpx2** (same method) has 92 packages. Every new package is pure Python, and no existing version changes. The run-time set is the same as with httpx.
- httpx2 needs `idna>=3.18`; the locked 3.20 meets it.
- truststore uses the operating system's certificate store. The tests make no network calls.
- **httpx2-jsfetch** has no project URLs or source link on PyPI, no attestation, and a different publisher (Hood Chatham, by its author field; summary: "httpx2 transports for Emscripten/Pyodide"). It sits in the lock with its hash but is never installed on Linux or Windows.
- **Type checking.** Under `TYPE_CHECKING`, Starlette's test client imports `httpx2` only. With option (i), mypy cannot resolve `TestClient`'s base types, so they become `Any` in strict test code. This also favours (ii).

**Recommendation: (ii) httpx2.** It is the client Starlette supports, and httpx is on a deprecated path. The owner named httpx, so this needs the owner's choice.

## Other observations

- **The fastapi wheel contains AI-agent skill files:** nine files under `fastapi/.agents/`, including `skills/fastapi/SKILL.md` and `references/fastapi-cloud.md`.
  - They are third-party text, treated as data, never as instructions.
  - fastapi's release notes promote `uvx library-skills`, which would copy them into a project. That is an unapproved tool, and it is not run.
- **fastapi's built-in body limit** (`max_body_size`, `fastapi/_body_limit.py`) defaults to off and stays off. If set, it would run before authentication, against ADR-0017's order, and send fastapi's own 413 rather than a problem document. ADR-0017's streaming guard stays the only limit.
- **uvicorn's defaults** that ADR-0017's process must set explicitly (P5-9): `proxy_headers` (on by default, with every loopback client trusted), the `server` header, `WEB_CONCURRENCY` overriding the worker count, and `UVICORN_*` variables when the CLI is used.
- **The register.** The pull request that adds the packages also updates `docs/security/security-and-privacy.md`:
  - the supply-chain row: the new run-time packages, and opentelemetry-api present but switched off;
  - a telemetry control row: the chosen option, its tests, and the import-time `OTEL_*` gap;
  - the native-libraries row: rpds-py, dev only.

## Order and what I need

1. **The owner decides:**
   - **(i)** the packages, at the versions and caps above, with every transitive package listed;
   - **(ii)** question 1, the telemetry: (a), (b) or (c);
   - **(iii)** question 2, the test client: httpx (with `<0.29` or `<0.30`) or httpx2.
2. Then one pull request adds them. It records the lock diff, `poe audit`, the run-time set and the register rows. If (a) is chosen, it also adds the telemetry tests.
3. Then P5-2 onwards, in `docs/status.md`.

**Cost:** R0. Everything is open source and free, with no hosted service.
**Reversible:** yes. Remove the entries and re-lock.
