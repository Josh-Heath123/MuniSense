"""CI installs the uv version that `required-version` starts at (TD-7, W35).

uv is pinned in two files that were kept in step by hand: `ci.yml` installs one exact
version with `astral-sh/setup-uv`, and `pyproject.toml`'s `required-version` refuses any
uv older than it. If CI ran a newer uv than the lower bound, the oldest uv the project
claims to support would never be tested; if older, every CI run would fail. The test also
keeps CI's download checked against a supplied SHA-256 (setup-uv's `require-checksums`).
"""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"
SETUP_UV_STEP = re.compile(
    r"uses: astral-sh/setup-uv@[0-9a-f]{40} # v[0-9.]+\n"
    r"\s+with:\n"
    r"(?P<inputs>(?:\s+[a-z-]+: .+\n)+)"
)
INPUT = re.compile(r"^\s+(?P<key>[a-z-]+): (?P<value>.+)$", re.MULTILINE)
LOWER_BOUND = re.compile(r">=\s*(?P<version>[0-9]+(?:\.[0-9]+)*)")


def _setup_uv_inputs() -> dict[str, str]:
    text = CI.read_text(encoding="utf-8")
    assert text.count("astral-sh/setup-uv") == 1, "ci.yml must install uv exactly once"
    steps = SETUP_UV_STEP.findall(text)
    assert len(steps) == 1, "ci.yml must install uv exactly once, pinned by commit SHA"
    return {m["key"]: m["value"].strip().strip('"') for m in INPUT.finditer(steps[0])}


def _required_version_lower_bound() -> str:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    bounds = LOWER_BOUND.findall(config["tool"]["uv"]["required-version"])
    assert len(bounds) == 1, "required-version needs exactly one lower bound"
    return str(bounds[0])


def test_ci_installs_the_lowest_uv_the_project_accepts() -> None:
    assert _setup_uv_inputs()["version"] == _required_version_lower_bound()


def test_ci_checks_the_uv_download_against_a_supplied_checksum() -> None:
    inputs = _setup_uv_inputs()
    assert inputs.get("require-checksums") == "true"
    assert re.fullmatch(r"[0-9a-f]{64}", inputs.get("checksum", ""))
