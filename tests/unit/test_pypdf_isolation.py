"""pypdf stays out of the API's runtime (E50; pre-P5 plan item 2, approved in E66).

import-linter cannot keep it out: rules 3 and 4b allow indirect imports, and persistence
imports ingestion's guards, so `services -> persistence -> ingestion -> pypdf` would pass.
These tests are the control:

- every module of `munisense.services` (the only entry point for interfaces) is imported in
  a fresh interpreter, and pypdf must not be loaded. P5 extends the list to `munisense.api`.
  This proves import time only: a code path that imports pypdf lazily inside a function
  (as `ingestion.pdf_text` does, in its child process) is not caught. P5 checks that the
  API cannot reach the citation check at run time.
- pypdf is declared only in the `ingestion` dependency group, never as a runtime or
  optional dependency or in another group, and that group is a default group, so local
  and CI installs keep it.
"""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

# Imports every module under the given packages, then prints the munisense and pypdf modules
# loaded. `src` goes first on the path, so no other copy of the package can be imported.
_PROBE = """
import importlib, json, pkgutil, sys
sys.path.insert(0, sys.argv[1])
for name in sys.argv[2:]:
    package = importlib.import_module(name)
    for info in pkgutil.walk_packages(package.__path__, name + "."):
        importlib.import_module(info.name)
loaded = sorted(sys.modules)
print(json.dumps({
    "munisense": [m for m in loaded if m.startswith("munisense.")],
    "pypdf": [m for m in loaded if m == "pypdf" or m.startswith("pypdf.")],
}))
"""

API_ENTRY_PACKAGES = ["munisense.services"]
# The probe must reach these, or it proves nothing: a services module, and the persistence
# module on the indirect path the docstring describes.
MUST_BE_IMPORTED = {"munisense.services.consumption", "munisense.persistence.repository"}


@pytest.mark.slow  # a fresh interpreter takes about 2.4 s; runs in `poe verify` and CI
def test_importing_the_services_layer_never_loads_pypdf() -> None:
    result = subprocess.run(  # noqa: S603  (fixed arguments, our own interpreter)
        [sys.executable, "-c", _PROBE, str(SRC), *API_ENTRY_PACKAGES],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    loaded = json.loads(result.stdout)
    assert set(loaded["munisense"]) >= MUST_BE_IMPORTED
    assert loaded["pypdf"] == []


def _pyproject() -> dict[str, Any]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _names(requirements: list[str]) -> set[str]:
    """PEP 503 normalised names of PEP 508 requirement strings."""
    names = set()
    for requirement in requirements:
        match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
        assert match, requirement
        names.add(re.sub(r"[-_.]+", "-", match.group(1)).lower())
    return names


def test_names_are_normalised() -> None:
    assert _names(["PyPDF~=6.21", "py_pdf!=6.0", "pypdf @ https://example.invalid/x.whl"]) == {
        "pypdf",
        "py-pdf",
    }


def test_pypdf_is_not_a_runtime_or_optional_dependency() -> None:
    project = _pyproject()["project"]
    assert "pypdf" not in _names(project["dependencies"])
    for extra in project.get("optional-dependencies", {}).values():
        assert "pypdf" not in _names(extra)


def test_pypdf_is_only_in_the_ingestion_group_which_is_installed_by_default() -> None:
    config = _pyproject()
    groups = config["dependency-groups"]
    assert _names(groups["ingestion"]) == {"pypdf"}
    for name, group in groups.items():
        if name != "ingestion":
            assert "pypdf" not in _names([g for g in group if isinstance(g, str)])
    assert set(config["tool"]["uv"]["default-groups"]) == {"dev", "ingestion"}
