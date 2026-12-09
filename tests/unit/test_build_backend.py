"""The build backend is `uv_build`, and every accepted uv is in its range (pre-P5 item 1, E66).

uv builds a project directly, with its own copy of the backend and nothing downloaded, only
when its own version lies inside the `uv_build` range and the project configuration is one its
built-in backend supports (uv's documented behaviour; shown with uv 0.13.10, locally and in CI).
Build requirements are not recorded in `uv.lock`, so a uv outside that range would download
`uv_build` (a wheel with a native binary) unlocked and unhashed, and run it. `required-version`
refuses any such uv, so its range must lie inside the `uv_build` range, with an upper bound.
This test checks the version ranges only; it cannot see a fallback to a downloaded backend.
"""

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLAUSE = re.compile(r"^\s*(?P<op>>=|<)\s*(?P<version>[0-9]+(?:\.[0-9]+)*)\s*$")

Version = tuple[int, ...]


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _range(specifier: str) -> tuple[Version, Version]:
    """`>=a,<b` as (a, b); anything else fails the test."""
    bounds: dict[str, Version] = {}
    for clause in specifier.split(","):
        match = CLAUSE.match(clause)
        assert match, f"unsupported clause {clause!r} in {specifier!r}"
        assert match["op"] not in bounds, f"two {match['op']} bounds in {specifier!r}"
        bounds[match["op"]] = tuple(int(part) for part in match["version"].split("."))
    assert set(bounds) == {">=", "<"}, f"{specifier!r} needs exactly >= and <"
    return bounds[">="], bounds["<"]


def _padded(version: Version) -> Version:
    return version + (0,) * (3 - len(version))


def test_a_range_is_read() -> None:
    assert _range(">=0.13.10,<0.14") == ((0, 13, 10), (0, 14))


@pytest.mark.parametrize("bad", [">=0.13.10", "~=0.13.10", ">=0.13.10,<0.14,<0.15", "==0.13.10"])
def test_other_specifiers_are_refused(bad: str) -> None:
    with pytest.raises(AssertionError):
        _range(bad)


def test_the_build_backend_is_uv_build_with_a_bounded_range() -> None:
    build = _pyproject()["build-system"]
    assert build["build-backend"] == "uv_build"
    assert len(build["requires"]) == 1
    name, _, specifier = build["requires"][0].partition(">=")
    assert name.strip() == "uv_build"
    _range(">=" + specifier)


def test_every_accepted_uv_builds_the_project_itself() -> None:
    config = _pyproject()
    backend = config["build-system"]["requires"][0].removeprefix("uv_build")
    backend_low, backend_high = _range(backend)
    uv_low, uv_high = _range(config["tool"]["uv"]["required-version"])
    assert _padded(uv_low) >= _padded(backend_low)
    assert _padded(uv_high) <= _padded(backend_high)


def test_the_project_is_a_package() -> None:
    assert "package" not in _pyproject()["tool"]["uv"]
