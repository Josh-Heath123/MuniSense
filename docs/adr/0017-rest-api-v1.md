# ADR-0017: Serve the calculation engine through a key-protected REST API v1

- **Status:** Accepted
- **Date:** 2026-12-08 (proposed; revised after code and security review); 2026-12-08 (accepted by the owner after the architect's review and a recorded re-review, E66)
- **Deciders:** Josh Heath (owner)
- **Relation to other Accepted ADRs:**
  - It amends two sentences of ADR-0012 section 6 (see section 7). **ADR-0012's text is not edited** (ADR-0001). Only its status line is marked "Section 6 amended by ADR-0017", as ADR-0004, ADR-0006 and ADR-0013 were marked for ADR-0016 (E61). This ADR says what the two sentences mean from now on.
  - It closes the question ADR-0004 left open: the API has its own schemas, not the domain's models (section 1). ADR-0004's text and status line are unchanged, because nothing in it is replaced.
  - It does not change ADR-0015.

## Context

The owner chose P5 next (W36, E65), with the prerequisites first. No P5 code is written until this ADR and the pre-P5 plan (`docs/reports/2026-12-08-pre-P5-plan.md`) are reviewed by the architect and approved by the owner.

The roadmap's P5 row: "Calculate, compare, list suppliers and tariffs, show sources. Hashed API keys, rate limits, RFC 9457 errors, usage counting. OpenAPI published". It is proven by contract tests from the spec, authentication tests and a security review. Its exit: the owner calls it with their own examples. P5 may start against test data while P3 waits, but cannot finish until P3 passes.

Already decided, and kept:
- FastAPI with Pydantic v2 (ADR-0002, D4).
- `api` imports only `services` and `platform` (overview rule 3, import-linter rule 3).
- Stateless calculations, no request bodies in logs, API keys stored as hashes. The owner decides what is stored about pilot organisations before P5 (ADR-0008).
- The overview's API conventions: `/v1`, money and rates as decimal strings, ISO 8601 with offsets, RFC 9457 errors with a stable `code`, provenance and verification status on every calculated line, cursor pagination, standard rate-limit headers.
- Zero spending: P5 runs on the owner's machine and in CI only. Hosting is a P9 decision.

Constraints from earlier phases ("Notes for later phases" in `docs/status.md`; the security register):
- **Consumption JSON:** read only through `services.consumption.parse_consumption_json`. It refuses duplicate keys and raises only `ConsumptionJsonError`, with fixed text. Customer quantities need a parser of the same kind. A check that interfaces never call `validate_json` on consumption themselves is required.
- **FastAPI's default handler for request validation errors** returns 422 with each error's `loc` (which can hold client-chosen keys) and `input` (the client's input). So it echoes input and must not be used.
- **The order of refusals** must be fixed when errors become responses (the P2 note on `NonMonthlyPeriodError`).
- **E62's notes:**
  - Comparisons from interval readings sum per part (calendar month, season, version, VAT rate) for flat, block and seasonal tariffs. This is an explicit conversion, noted on the result.
  - Time-of-use input on a tariff without time of use stays refused, and so do exports on a tariff without a credit.
  - Interval readings are labelled by interval start and cover the period midnight to midnight SAST.
- **Database logging:** engines keep `hide_parameters=True`, and the PostgreSQL logging policy applies. Persistence errors keep their driver error on `__context__` (host, role), so they must never be logged with their chain.
- **Input budget:** the register asks P5 for a request body limit *and* a CPU and time budget for consumption input.
- **pypdf** stays out of the API's runtime (E50; pre-P5 plan item 2).

## Decision

### 1. Shape and contract

**Endpoints.** Every path is under `/v1`. P5 builds only these:

| Method and path | Key | What it does |
| --- | --- | --- |
| `POST /v1/bills` | yes | Price one bill: a tariff (supplier and code), a period, consumption (any `ConsumptionProfile` form) and optional customer quantities. The tariff version is chosen by the period, and by record time when `as_known_at` is given. |
| `POST /v1/prepaid-purchases` | yes | The kWh a rand amount buys, given the month's earlier purchases. |
| `POST /v1/comparisons` | yes | The same consumption priced on up to N named tariffs (N from settings, proposed 5; see section 2), with E62's per-part conversion noted on each result. |
| `GET /v1/suppliers` | yes | List suppliers (cursor-paginated). |
| `GET /v1/suppliers/{supplier}/tariffs` | yes | List tariffs (cursor-paginated). |
| `GET /v1/tariffs/{supplier}/{code}/versions/{effective_from}` | yes | One published version, with every value's citation and status. |
| `GET /v1/sources/{sha256}` | yes | A source document's manifest entry (title, URL, retrieval date, hash). PDFs are not served in P5. |
| `GET /v1/health` | no | Liveness only: a fixed body. It does **not** touch the database, so it cannot be used to make the server do work. |
| `GET /v1/openapi.json` | no | The contract: bytes built once at start-up and served as they are. |

**The API's own schemas.** `services` returns its own result and error types. `api` turns them into response models defined in `api`, and never imports or exposes domain models. This closes ADR-0004's open question ("whether the API reuses domain models or has its own schemas"): the API has its own schemas, so the domain can change without changing the public contract.

**The committed contract.**
- FastAPI generates the OpenAPI document from `api`'s models. A copy is committed as `docs/api/openapi-v1.json`, and a test fails if the two differ. Every contract change therefore shows in review (docs/README already expects this snapshot).
- **Contract tests** call every endpoint, for every documented status and some undocumented ones, through the in-process ASGI client. They validate each response body against the **committed JSON document's** schema for that status and content type. A missing documented status, or an undocumented one, fails.
- Validating against the committed JSON needs a JSON Schema validator. P5's dependency task will propose `jsonschema` (dev only), with its transitive packages, for the owner's approval. **Without it**, the tests could only check responses with the same Pydantic models that generate the schema. That is close to circular: it would prove the snapshot is current, not that responses match it. The report would say so.

**No interactive docs page.** Swagger UI and ReDoc load JavaScript from a CDN, so they are switched off (`docs_url=None`, `redoc_url=None`).

### 2. Reading requests, in this order

Each step happens before the next. Nothing reads the body before step 4.

1. **Authenticate** from headers only (section 4). Failures get 401.
2. **Rate limit** (section 4). Over the limit gets 429.
3. **Content type** must be `application/json` on `POST` endpoints. Anything else gets 415.
4. **Size, while streaming.** A small ASGI middleware counts the bytes `receive()` delivers and stops at the limit with 413. It does not trust `Content-Length`, so chunked bodies are counted too (a declared length over the limit is refused at once). Nothing calls `request.body()` before this step. uvicorn has no request-body limit of its own, so this middleware is the only one.
   - **Limit: 2 MiB** (setting `MUNISENSE_API_MAX_BODY_BYTES`), chosen from sizes measured on 2026-12-08 with the real `IntervalReadings` shape (31 days; `"0.123"` used, `"0.045"` exported; "indented" is `json.dumps(indent=1)`):

     | Interval | Compact JSON, use only | Compact, with exports | Indented (`indent=1`), with exports | Parse time (largest) |
     | --- | --- | --- | --- | --- |
     | 60 min | 42 KB | 60 KB | 75 KB | under 0.01 s |
     | 30 min | 85 KB | 119 KB | 150 KB | under 0.01 s |
     | 15 min | 170 KB | 238 KB | 301 KB | 0.016 s |
     | 5 min | 509 KB | 714 KB | 902 KB | 0.10 s |
     | 1 min | 2.5 MB | 3.6 MB | 4.5 MB | 0.38 s |

   - Measured the same way, a 5-minute month with exports is 1,017,853 bytes with `indent=2` and 1,249,989 bytes with `indent=4`, so 1 MiB would refuse common pretty-printed layouts. **2 MiB** takes a 5-minute month with 4-space indentation, with about 40% to spare. The size limit is **only a byte guard**: at 2 MiB it would admit a compact month of 2-minute readings (1.8 MB with exports), 3-minute or 4-minute readings in any measured layout, and refuse only 1-minute months (2.5 MB compact). Interval length is therefore limited explicitly, in step 5.
5. **Parse with fixed text.** Each endpoint takes the raw bytes and calls a services parser: `parse_consumption_json`, plus new ones for customer quantities, bill requests, purchases and comparisons, built the same way.
   - The bytes are decoded to text inside the parser, and a failure gets fixed text. A `UnicodeDecodeError`'s own message quotes the offending byte, so it is never shown.
   - Duplicate keys are refused.
   - Pydantic runs strict with `hide_input_in_errors=True`.
   - Only a services error with fixed text and Pydantic's error type codes leaves the parser.
   - Decimals use the domain's `ExactDecimal` grammar (strings only).
   - FastAPI's body validation is not used, and its `RequestValidationError` handler is replaced (section 3).
   - **Two limits on interval readings**, each a fixed-text 422 with a stable code. Both are checked in the parser, before any pricing or conversion, the comparison service's per-part conversion included. Tests show that each refusal comes before any engine call.
     - readings shorter than **5 minutes** are refused (`interval_too_short`);
     - more than **8,928 readings**, a 31-day month of 5-minute readings, are refused (`too_many_readings`).

     The domain accepts any length that divides an hour and up to 44,640 readings (ADR-0016, `MAX_INTERVALS`); the API does not. Without the second limit, the byte guard alone would admit a usage-only request of about 36,000 to 39,000 five-minute readings over several months (about 57 bytes each, compact). So the largest accepted request is bounded by readings, not bytes: 8,928, which is a month of 5-minute readings, or about 93 days of 15-minute readings, or 372 days of hourly ones. **Both limits were decided by the owner (E66), to be revisited after the buyer interviews.** Shorter readings can be sent as 5-minute, 15-minute or hourly sums, and longer periods in several requests.
   - **A test** (an AST scan of `src/munisense/api`) fails if `api` calls `validate_json`, `model_validate_json` or `TypeAdapter`. This is the P4-4 check.
6. **Request-level checks** (period shape; supplier, tariff and version found; version in force): 404 or 422.
7. **The engine's refusals**, in the order the engine raises them. The order is documented per endpoint and fixed by tests.

**Time budget.** Parsing is cheap (table above). The cost is pricing. P5 measures the largest accepted request, which the reading limits in step 5 cap at 8,928 readings (a 31-day month of 5-minute readings, the largest single bill with exports), priced on a comparison of N tariffs, the time-of-use classifier included. N and the size limit are set so that it prices in under **2 s** on the owner's machine. A test on that request fails if it takes longer than an agreed multiple of that time on CI. There is **no pre-emptive timeout**, because CPU-bound pricing in one worker cannot be interrupted safely. The bounds on input are the control, and the single-worker limit is recorded.

### 3. Errors

- **Format.** Every error is `application/problem+json` (RFC 9457), with `type` (a stable URI under `/v1/problems/…`), `title`, `status` and a stable `code`. An optional `detail` is built only from fixed text, error type codes and values the server chose, never from client input.
- **How errors are translated.** `services` translates every error it can raise into a `ServiceError` carrying a stable `code` from a closed enumeration: domain errors (`DomainError` subclasses), its own parser errors, and persistence's `DatabaseUnavailableError` and `DatabaseNotReadyError`. `api` maps each `code` to a status. So `api` never imports `domain` or `persistence`; re-exports through `services`, which import-linter's indirect-import setting would allow, are not relied on.
  - A test walks every `DomainError` subclass and fails if `services` has no translation for it.
  - Another fails if any `code` lacks a status in `api`.
- **Handlers for everything the framework answers itself:**
  - Starlette's `HTTPException`: 404 for unknown paths, 405 for wrong methods, and malformed path parameters;
  - `RequestValidationError`;
  - errors raised in middleware.

  All of them give problem documents with fixed text. Tests cover each case with a marker string in the path, the query and the body, and assert that the marker appears in no response.
- **Unhandled exceptions.** An innermost catch-all middleware turns any exception into a fixed 500 problem and **does not re-raise**. Starlette's `ServerErrorMiddleware` re-raises, and uvicorn would then log the full traceback and chain. The catch-all logs only the request ID and the exception's type name.
- Debug is off unless a development setting turns it on, and that setting is refused outside development.

### 4. Keys, limits and usage

**Key format.** `msk_<key id>_<secret>`:
- the key id is 8 random bytes and the secret 32, both from `secrets`;
- each is RFC 4648 base32, **unpadded and lower case**, with exact lengths of 13 and 52 characters.

Anything else is refused before any lookup.

**Transport.** The key goes in `Authorization: Bearer msk_…` only. A key anywhere else (query string, other headers) is never read. Query strings are never logged.

**Storage.**
- Only the key id, the SHA-256 digest of the decoded secret bytes and the metadata are stored. A secret with 256 bits of entropy gains nothing from a slow password hash.
- The key id is looked up, then the digest compared with `hmac.compare_digest`. When the id is unknown, a dummy digest is compared, so both paths cost the same.
- A malformed key, an unknown id, a wrong secret and a revoked key all get **one identical 401** body.
- Revocation takes effect at the next request: there is no cache.
- Key ids appear in logs, so they are treated as public.

**Issuing and revoking.**
- `poe api-key issue` and `poe api-key revoke` connect as the migration role, never as the application role.
- **Only the owner runs them; Claude Code does not**, because the secret would enter a model transcript.
- `issue` prints the key once to a terminal, refuses to run if output is not a terminal, and never logs it.
- There is no key endpoint and no self-service.

**What a key record holds.** The key id, the digest, a **label** and an **organisation handle**, both constrained to `^[a-z][a-z0-9_-]{1,39}$` (the `verifier` pattern) and tested, and the created and revoked times.

**The owner's decision under ADR-0008: no contact details in MuniSense.**
- The organisation handle is opaque, for example `pilot-01`. Names and email addresses stay with the owner, outside MuniSense.
- This is **pseudonymous data about a juristic person, not "no personal information"**:
  - the key records, usage counts and logs that carry key ids are activity records about an organisation the owner can identify;
  - the owner's own mapping from handles to organisations is personal information the owner holds.
- **Retention (decided by the owner, E66):**
  - key records: while active, and 13 months after revocation;
  - `api_usage` rows: 13 months;
  - request logs: not stored by MuniSense in P5. They go to the terminal of a local process and are not redirected to a file (P5 adds this to `docs/development.md`). Their retention is a P9 hosting question.
- **How retention is applied: `poe api-access purge`.** P5 builds it **before any pilot key is issued**.
  - Only the owner runs it. Like `issue` and `revoke`, it connects as the migration role, never as the application role, which cannot delete.
  - **Dates, not timestamps.** `api_usage.day` is the request's date in SAST. The purge compares a key's revocation as its SAST date too. Its cutoff is today's SAST date, read by the command (not the domain), less 13 calendar months; when that month has no such day (29 to 31 March, for example), the cutoff is the last day of that month.
  - **In one transaction** it deletes, in this order:
    - the `access.api_usage` rows whose `day` is before the cutoff;
    - every remaining `access.api_usage` row of the keys about to be purged (a request verified just before revocation may be counted after it);
    - the `access.api_key` records whose revocation date is before the cutoff.
  - `api_usage.key_id` references `api_key` with `ON DELETE RESTRICT`, so any row the purge missed fails it loudly instead of being left behind.
  - It prints only the number of rows deleted from each table and the oldest remaining `day` and revocation date, never key ids. A failure is reported by exception type name only (a foreign-key error's detail names the key id).
  - Tests cover the cutoff a day either side, the 31st of a month and 29 February, and a key revoked on the cutoff day with usage on that day.
  - **When it runs.** The owner runs it at least once a month while any row exists in `access.api_key` or `access.api_usage`, and before each phase gate. P5 adds this to `docs/development.md`. Each gate report from P5 until the purge runs on a schedule (TD-23, P9) quotes the last run's output.
  - **What that delivers.** A row becomes due 13 months after its date and is deleted at the next run, so with monthly runs it is held for at most about 14 months. The 13 months are the point at which data becomes due for deletion, not a guarantee to the day. This was added by Claude Code to the owner's E66 text, for the owner to accept or change.
- The register row "Pilot organisations' API keys and contact details" is updated to say exactly this. Whether pseudonymous per-organisation data of this kind is personal information under POPIA, and the retention periods, are added to the items needing formal verification.

**Rate limits.**
- **Per verified key:** in process, a fixed window, limits from settings (proposed 60 requests a minute and 5,000 a day).
- **For everything without a verified key** (missing or failed authentication, `health`, `openapi.json`): one shared limit, proposed 30 a minute.
- Counters are keyed only by verified key ids, plus the one shared bucket, so they cannot grow without bound.
- **Headers.** `RateLimit-Policy` and `RateLimit`, from the IETF httpapi rate-limit header draft, go on every response to an authenticated request. The draft's revision is pinned in the code and the API documentation when P5 builds it, because its syntax has changed between revisions. 429 also carries `Retry-After`.
- Counters reset on restart and hold for **one process only**. P5 runs one worker; a shared store is a P9 hosting question (tech debt).
- **Known gap (TD-22, for P9):** authentication comes first (section 2), so any well-formed key (an unknown id, a known id with a wrong secret, or a revoked key) costs one database lookup, and a pooled connection, before any rate limit applies. A malformed key costs none. Such a request counts against the shared limit, but even when that limit is used up, the lookup happens before the 429. Key ids are public, so a client holding one can also use up the shared limit that `health` and `openapi.json` share; P9 looks at this with TD-22.
- The single-process rate-limit store is TD-24.

**Usage counting.**
- `api_usage(key_id, day, endpoint, status_class, count)`, upserted once per request after the response.
- `endpoint` is the **route template**, or the fixed value `unmatched`, never the raw path.
- No bodies, inputs or client IP addresses are stored.
- A failure to count never changes the response, and is logged by type name only.
- It serves the owner's P5 to P8 pricing question.

### 5. Logging, headers and time

**Logs.**
- One line per request: request ID, route template (or `unmatched`), method, status, duration and key id.
- **Never** a body, a query string, a raw path or a client IP address.
- The request ID is generated by the server and returned in `X-Request-ID`. A client's own `X-Request-ID` is ignored, never echoed or logged.

**uvicorn's own logs.**
- uvicorn runs with its access log **off** (`--no-access-log`). Its access line holds the client address, the raw path and the query string.
- The `uvicorn.error` logger is configured to drop `exc_info`.
- **A test starts the real server process** and checks its stderr for a marker after these requests:
  - requests with the marker in the path, the query and the body;
  - an exception whose message holds the marker.

  In-process tests cannot see the server's logs.

**Libraries.**
- **Logging: the standard library's `logging`** with a small JSON formatter in `platform`, **not structlog**. `docs/quality/standards.md` and the overview name structlog; they are updated in P5. structlog would be another dependency for what one formatter does.
- **Settings: the existing `platform.settings`, not pydantic-settings**, which the overview names, for the same reason.

**Response headers.** Every response carries `Cache-Control: no-store` (bills carry consumption data) and `X-Content-Type-Options: nosniff`.

**Time.** The clock is read in `services` (or injected), never in the domain. A request without `as_known_at` uses the current time.

### 6. Running it

- **Server.** uvicorn, one worker, bound to 127.0.0.1 by default, with no TLS (local only). It starts with `poe api` in development. An API-only install (pre-P5 plan item 2) runs `python -m munisense.api` in its own environment.
- **Dependencies, each for the owner's approval in P5's first task** with versions, licences and transitive packages, as P2-2 did:
  - **fastapi**, chosen by ADR-0002;
  - **uvicorn**, which is new, and its h11 and click;
  - **httpx**, dev only, for the test client;
  - **jsonschema**, dev only, for the contract tests (section 1).

  Accepting this ADR approves none of them.
- **Privileges.** The application role keeps its read-only default and SELECT on the projection (unchanged). It gets:
  - SELECT on `access.api_key` only (no INSERT, UPDATE or DELETE), so a compromised API process cannot mint keys or undo a revocation;
  - SELECT, INSERT and UPDATE on `access.api_usage` only, used in one explicit read-write transaction per request.

  The role tests are **extended, not weakened**: every other write must still be refused, `api_key` writes included.
- The application runs as an installed package, which needs the build backend (pre-P5 plan item 1).

### 7. State that is not a projection

ADR-0012 and ADR-0003 make the database a disposable projection of the committed files, and ADR-0015 rebuilds it by refilling the loader's tables in the `munisense` schema. Keys and usage counts are not in the files.

**They live in a separate schema, `access`.** Only the superuser bootstrap can create schemas: the migration role lacks CREATE on the database (`persistence/bootstrap.py`; ADR-0015). So:
- `poe db-bootstrap` creates `access`, owned by the migration role, with `REVOKE ALL ON SCHEMA access FROM PUBLIC` and `USAGE` for the application role.
- A migration creates only the two tables and their grants.
- The application role's connections pin `search_path` to `munisense`, so code names these tables with their schema (`access.api_key`).

As for rebuilds and amendments:
- **The loader and `db-rebuild` never touch it.** ADR-0015's schema check is already limited to `munisense` (`pg_tables WHERE schemaname = 'munisense'`), so it is unaffected.
- **The determinism test is unaffected**, because it dumps only the loader's tables.
- **ADR-0012 section 6** is amended in two sentences. Its text is not edited; its status line is marked "Section 6 amended by ADR-0017". From now on:
  - "Nothing else writes the database" is read as "Nothing else writes the `munisense` schema";
  - "the application role only reads" is read with the two exceptions in section 6 (`access.api_usage` writes, `access.api_key` reads).
- **`alembic downgrade base`**, the drift procedure in `docs/development.md`, would drop the `access` tables and every key with them. The procedure gets a warning, and keys are re-issued afterwards.
- **Losing the Docker volume loses every key and usage count.** In P5 that is accepted: the owner re-issues keys. Backups are a P9 hosting question.

The overview's data model planned `organisation`, `api_key` and `usage_event`. This ADR has no `organisation` table (the opaque handle only), `api_key`, and `api_usage` as daily counts in place of `usage_event`. The overview is updated in P5.

### 8. Not in P5

- Hosting, TLS and a public URL (P9).
- CORS: there are no browser clients.
- Endpoints that write tariffs: the console (P6) and the publish step do that.
- The MCP server (P7).
- Serving PDFs.
- Caching.
- More than one worker.

## Consequences

**Good:**
- Every rule the register relies on gets an enforcing test at the interface, including the real server's logs:
  - the size limit on streamed bodies;
  - fixed-text parsing;
  - no echoed input;
  - no body, path or query logging;
  - hashed keys and identical 401s.
- The committed contract makes every API change visible in review.
- Rebuilds stay what ADR-0015 made them.

**Bad:**
- Replacing FastAPI's body validation means a hand-written parser per endpoint, so there is more code, and its mapping needs tests.
- In-memory rate limits do not survive a restart or a second worker.
- Any well-formed key costs a database lookup before any rate limit applies (TD-22, P9).
- Retention depends on the owner running `poe api-access purge`; nothing runs it on a schedule in P5 (TD-23, P9). Rows are held up to about 14 months with monthly runs.
- The time budget is enforced by bounds and a test, not by a timeout.
- The API refuses interval readings shorter than 5 minutes, and requests of more than 8,928 readings. The domain accepts both.
- The `access` schema is the first database state outside the files: it is lost with the volume in P5 (accepted by the owner, E66).
- New dependencies beyond ADR-0002's FastAPI: uvicorn with h11 and click, plus dev-only httpx and jsonschema. Each is approved separately.

**Cost now and later:** R0 in P5: local only, open-source dependencies. Hosting, backups, a shared rate-limit store and TLS are P9 decisions and may cost money.

**Reversibility:** most of this is internal. The URL shape, the problem `code` values, the key format and the authentication header become public once pilot users hold keys. Changing them then needs `/v2` or a re-issue of keys.

## Alternatives considered

| Option | Why not |
| --- | --- |
| FastAPI's own body validation and default 422 | Echoes client input (`input`, and `loc` with client-chosen keys); merges duplicate JSON keys silently |
| A slow password hash (Argon2, bcrypt, or the standard library's scrypt) | Slow hashes protect low-entropy secrets; these secrets are 256-bit random, so a slow hash only adds latency |
| Store pilot contact details with the key | Direct identifiers in the database, with POPIA duties (ADR-0008); not needed to run P5 |
| Keys and usage in the `munisense` schema | A rebuild (ADR-0015) would refuse them or wipe them; they are not a projection of the files |
| Rate limits in PostgreSQL or Redis | Redis is another service; PostgreSQL adds a write per request for a one-process local API. Revisit at P9 |
| A 64 KiB or 1 MiB body limit | 64 KiB refuses even a compact month of 15-minute readings (170 KB, measured); 1 MiB refuses a 5-minute month pretty-printed with 4 spaces (1.25 MB, measured) |
| Contract tests from the same Pydantic models only | Close to circular; offered only as the fallback if `jsonschema` is not approved, with the limitation stated |
| A rate-limiting or schema-testing framework (slowapi, schemathesis) | Larger dependencies for what a few dozen lines and the committed schema do |
| structlog and pydantic-settings, as the overview says | Two more dependencies for what the standard library and the existing settings module cover |
| A hand-written OpenAPI file as the source | Two sources of truth; FastAPI generates the contract and the snapshot test fixes it |
| Serve the API publicly in P5 | Costs money and needs the legal opinion (P9) |
