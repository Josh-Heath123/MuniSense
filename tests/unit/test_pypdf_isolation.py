"""pypdf stays out of the API's runtime (E50; pre-P5 plan item 2, approved in E66).

import-linter cannot keep it out: rules 3 and 4b allow indirect imports, and persistence
imports ingestion's guards, so `services -> persistence -> ingestion -> pypdf` would pass.
These tests are the control:

- every module of `munisense.services` (the only entry point for interfaces) is imported in
  a fresh interpreter, and pypdf must not be loaded. P5 extends the list to `munisense.api`.
- pypdf is declared only in the `ingestion` dependency group, never as a runtime
  dependency, and that group is a default group, so local and CI installs keep it.
"""

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"

# Imports every module under the given packages, then prints the loaded pypdf modules.
_PROBE = """
import importlib, pkgutil, sys
sys.path.insert(0, sys.argv[1])
for name in sys.argv[2:]:
    package = importlib.import_module(name)
    for info in pkgutil.walk_packages(package.__path__, name + "."):
        importlib.import_module(info.name)
print(sorted(m for m in sys.modules if m == "pypdf" or m.startswith("pypdf.")))
"""

API_ENTRY_PACKAGES = ["munisense.services"]


def test_importing_the_services_layer_never_loads_pypdf() -> None:
    result = subprocess.run(  # noqa: S603  (fixed arguments, our own interpreter)
        [sys.executable, "-c", _PROBE, str(SRC), *API_ENTRY_PACKAGES],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def _pyproject() -> dict[str, object]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _names(requirements: object) -> set[str]:
    assert isinstance(requirements, list)
    return {
        str(r).split(";")[0].split("[")[0].split("<")[0].split(">")[0].split("=")[0].strip()
        for r in requirements
    }


def test_pypdf_is_not_a_runtime_dependency() -> None:
    project = _pyproject()["project"]
    assert isinstance(project, dict)
    assert "pypdf" not in _names(project["dependencies"])


def test_pypdf_is_in_the_ingestion_group_which_is_installed_by_default() -> None:
    config = _pyproject()
    groups = config["dependency-groups"]
    assert isinstance(groups, dict)
    assert _names(groups["ingestion"]) == {"pypdf"}
    tool = config["tool"]
    assert isinstance(tool, dict)
    assert set(tool["uv"]["default-groups"]) == {"dev", "ingestion"}
