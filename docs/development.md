# Development setup

This page describes how the owner's machine is set up. The portable quick start is in the [README](../README.md#quick-start). This page adds the Windows and WSL2 details, and the commands that need Docker.

## Windows with WSL2

Everything runs inside WSL2 (Ubuntu), so local development matches CI and future hosting.

1. **WSL2.** In PowerShell as administrator, run `wsl --install -d Ubuntu-24.04`. The project uses Ubuntu 24.04 with a normal, non-root user. Restart, then open "Ubuntu" from the Start menu and create your Linux user. Skip this if you already have WSL2 with Ubuntu (`wsl -l -v` shows `VERSION 2`).
2. **Docker Desktop.** Install it from docker.com. In Settings, open Resources, then WSL integration, and enable your Ubuntu distribution. Docker Desktop is free for personal use and small businesses.
3. **Tools inside Ubuntu:**
   ```bash
   sudo apt update && sudo apt install -y git unzip build-essential gh
   curl -LsSf https://astral.sh/uv/0.13.10/install.sh | sh   # CI's version; see below
   exec $SHELL
   uv python install 3.13
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   gh auth login
   gh auth setup-git
   ```
   In this repository, commits use the owner's GitHub noreply address, set with `git config user.email` inside the repository. GitHub refuses pushes that would publish a private address.
4. **Claude Code inside Ubuntu:** `curl -fsSL https://claude.ai/install.sh | bash`, then `claude --version`.
5. **This repository** lives at `C:\MuniSense\MuniSense`, so the architect chat in the Claude desktop app can read it. Work on it from Ubuntu at `/mnt/c/MuniSense/MuniSense`, and use git from Ubuntu (not Windows git) for this repository. Linux reaches files on `C:` slowly, so the Python environment is kept on the Linux side. Add this shortcut once:
   ```bash
   echo "alias munisense='cd /mnt/c/MuniSense/MuniSense && export UV_PROJECT_ENVIRONMENT=\$HOME/.venvs/munisense'" >> ~/.bashrc
   exec $SHELL
   ```
   Then start every session with `munisense` followed by `claude`.

   **Never run `uv sync --no-default-groups` (or `--no-group`) in this environment:** `uv sync` is exact, so it would remove the development tools and pypdf. An install without them (the API-only install, P5) goes in its own environment, with `UV_PROJECT_ENVIRONMENT` set to another path in the same command.

   **uv's version** must stay inside `required-version` in `pyproject.toml` (`>=0.13.10,<0.14`); outside it every uv command fails. Install and update it by naming the version CI uses (`uv self update 0.13.10`), never plain `uv self update`.

   **Careful:** `UV_PROJECT_ENVIRONMENT` applies to every uv project in that shell, and to every other checkout of MuniSense itself (a clone or a `git worktree`): since the project is installed editable, a `uv sync` or `uv run` there points the shared environment's `munisense.pth` at that checkout's `src`, and anything run without a re-sync here (`uv run --no-sync`, the environment's `python`) imports the other copy. Give other checkouts their own environment (`unset UV_PROJECT_ENVIRONMENT` in the same command). A `uv sync` (or a `uv run` that syncs) in any **other** project directory re-syncs MuniSense's environment to that project and removes MuniSense's packages (it happened once, on 2026-12-08). Before running uv elsewhere, `unset UV_PROJECT_ENVIRONMENT` in the same command. To repair, run `uv sync --locked` in this repository.
6. **Optional system tools** for documents and assets:
   - `poppler-utils` renders scanned PDF pages (E30).
   - `librsvg2-bin` renders the README assets (E44).

   Install both with `sudo apt install poppler-utils librsvg2-bin`.

## Commands

```bash
cp .env.example .env        # optional: local settings (the defaults work)
docker compose up -d db     # PostgreSQL 17: databases munisense_dev and munisense_test (needed from P2)
uv sync                     # install locked dependencies, with the dev and ingestion (pypdf) groups
uv run poe db-bootstrap     # once per volume, after uv sync: the two roles, the munisense schema, btree_gist
uv run alembic upgrade head # the schema, as the migration role (MUNISENSE_MIGRATION_DATABASE_URL)
uv run poe db-rebuild      # the schema, then every table rebuilt from data/ (*_dev or *_test only)
uv run alembic downgrade base  # first, if you edited a migration you had already applied locally: db-rebuild does not reset it (ADR-0015)
uv run pre-commit install   # git hooks: file checks, ruff, gitleaks; refuses a push to main (needs Docker)
uv run poe fmt              # format and auto-fix
uv run poe check            # lint, types, fast tests (the Stop hook runs this)
uv run poe demo             # the README's example bill, from the published data via the dev database (after db-rebuild)
uv run poe publish <draft> --reason "..." [--supersedes <id>] [--check]
                            # publish a draft (ADR-0012); --check runs every check, writes nothing
uv run poe publish --withdraw <id> --reason "..."   # withdraw a publication
uv run poe publications-check [--base <ref> [--pull-request]]   # what CI checks about publications (P2-9)
uv run poe verify           # everything CI runs (offline)
uv run poe audit            # dependency vulnerability audit (needs network)
uv run mutmut run           # mutation testing of domain.billing and time of use (slow; run it in a clone outside the repository folder, see docs/quality/mutation-p4-15.md)
```

## Caches

The ruff, pytest, mypy and Hypothesis caches live in `~/.cache/munisense/`, off the `/mnt/c` disk, whose per-file overhead slowed `poe check` (W19). Each tool reads the location from `pyproject.toml` (`[tool.ruff] cache-dir`, `[tool.pytest.ini_options] cache_dir`, `[tool.mypy] cache_dir`) or, for Hypothesis, from `tests/conftest.py`, so it holds whatever runs the tool. One shared Hypothesis database serves every clone under the same home folder; CI starts with an empty one. The import-linter cache (`verify` only) still sits in the repository. Do not pass `-p no:cacheprovider` to pytest: it removes the `cache_dir` setting, which strict config then refuses.

## Database settings

Settings are read from the process environment (`src/munisense/platform/settings.py`). Only docker compose reads the local settings file; Python does not, so if you change the port or a password there, export the matching `MUNISENSE_*` URLs too. While `MUNISENSE_ENVIRONMENT` is `local` (the default, which includes CI), every host must be loopback and unset URLs use the published local defaults. Any libpq `PG*` environment variable is refused. Run `uv run poe db-bootstrap` once per volume before the database tests (`tests/integration`, marked `db`). They refuse any database whose name does not end in `_test` and connect as:

- `munisense_app`: reads only (`SELECT`); this is what the application uses;
- `munisense_migration`: owns the `munisense` schema; migrations and the loader use it.

Neither is a superuser. Only the bootstrap's own tests (`tests/integration/bootstrap`, also marked `db_admin`) connect as the local superuser. Every connection uses `gssencmode=disable` and `require_auth=scram-sha-256`.

`CLAUDE.md` has the rules for working on the code, and `docs/README.md` maps every document.

## Publishing

`uv run poe publish` turns a draft into an immutable publication under `data/tariffs/` or `data/vat/` (ADR-0012). It refuses, listing every reason, unless the draft sits in its folder, every citation passes the citation check (or is honestly `no_text_layer`, or is a listed drawn item flagged `drawn: true`: ADR-0016 point 5), every `Verified` value agrees with the computed text check (`Verified(text_check=drawn)` only on a `drawn` outcome), and the version overlaps no current publication of the same tariff that it does not supersede. Record time is the moment you run it. Run it with `--check` first; then run it for real, commit the new file together with the removed draft, and open a pull request. A correction is `--supersedes <id>`; if it moves the effective date into another tariff year, its draft sits in that year's folder. A mid-year amendment is two publications in one pull request, the shortening revision first. `--by <handle>` records who published (default `owner`; a pseudonymous handle, never a name). The command reads `data/` under the working directory. Exit codes: 0 published (or would publish), 1 refused, 2 wrong arguments, 3 published but the draft could not be removed (remove it by hand). Never edit a published file.

CI checks a publication's pull request with `uv run poe publications-check --base origin/main --pull-request`; run it yourself before pushing. If CI says a publication was recorded more than 24 hours before the run, publish it again on the same branch: restore the draft from git (`git restore --source=main -- <draft>` or the commit that removed it), delete the unmerged publication file, commit, and run `poe publish` again. Merge soon after CI passes, or re-run CI first (ADR-0012 section 5). A force-push to `main` makes the push check fail (its previous commit is no longer in history), by design.
