"""W4-01 (R1214-ARC-04): the dependency manifests agree, and every third-party import is declared or listed as optional.

requirements.txt is the authoritative runtime manifest. pyproject.toml must list the same packages with the same
version ranges, each hash lock must pin every package its inputs name, and the frozen build must name the lazily
imported runtime packages. A package the code imports that no manifest declares must be listed in OPTIONAL_IMPORTS
with the fallback that makes it optional.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# Imported only inside try/except ImportError, with a working fallback; deliberately not runtime dependencies.
OPTIONAL_IMPORTS = {
    "requests": "src/market_data.py falls back to urllib for every call; installed only by requirements-dev.lock",
    "psutil": "admin_app/processes.py falls back to a plain pid check",
}
# Import name -> distribution name, where they differ.
IMPORT_TO_DIST = {"webview": "pywebview"}
# Runtime packages imported lazily (inside a function), which PyInstaller's static analysis cannot see.
LAZY_RUNTIME_IMPORTS = ("segno", "pypdf")
SCANNED = ("src", "financial_trends_reporter", "admin_app", "main.py")


def _requirement_lines(path: Path) -> dict[str, str]:
    """name -> specifier, for each requirement line (comments and blank lines skipped)."""
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$", line)
        out[_norm(m.group(1))] = m.group(2).replace(" ", "")
    return out


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _locked(path: Path) -> set[str]:
    return {_norm(m.group(1)) for m in re.finditer(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==", path.read_text(encoding="utf-8"), re.M)}


def test_pyproject_lists_exactly_the_runtime_manifest():
    runtime = _requirement_lines(ROOT / "requirements.txt")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    declared = {}
    for spec in project:
        m = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$", spec)
        declared[_norm(m.group(1))] = m.group(2).replace(" ", "")
    assert declared == runtime


@pytest.mark.parametrize("lock, inputs", [
    ("requirements.lock", ("requirements.txt",)),
    ("requirements-dev.lock", ("requirements.txt", "requirements-gateway.txt", "requirements-dev.txt")),
    ("requirements-build.lock", ("requirements.txt", "requirements-build.txt")),
])
def test_each_lock_pins_every_package_its_inputs_name(lock, inputs):
    pinned = _locked(ROOT / lock)
    for name in inputs:
        missing = set(_requirement_lines(ROOT / name)) - pinned
        assert not missing, f"{lock} does not pin {sorted(missing)} from {name}: re-run tools/lock_requirements.py"


def test_frozen_build_names_the_lazily_imported_runtime_packages():
    spec = (ROOT / "retirement_planner.spec").read_text(encoding="utf-8")
    for name in LAZY_RUNTIME_IMPORTS:
        assert f'"{name}",' in spec, f"retirement_planner.spec hidden_imports should name {name}"
        assert _norm(name) in _requirement_lines(ROOT / "requirements.txt")


def _third_party_imports() -> dict[str, str]:
    local = {p.name for p in ROOT.iterdir() if p.is_dir()} | {p.stem for p in ROOT.glob("*.py")}
    local |= {p.stem for p in (ROOT / "src").glob("*.py")}  # bare sibling-module fallbacks inside src/
    found: dict[str, str] = {}
    for rel in SCANNED:
        base = ROOT / rel
        for f in ([base] if base.is_file() else sorted(base.rglob("*.py"))):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    mods = [node.module]
                else:
                    continue
                for mod in mods:
                    top = mod.split(".")[0]
                    if top not in sys.stdlib_module_names and top not in local:
                        found.setdefault(top, str(f.relative_to(ROOT)))
    return found


def test_every_third_party_import_is_declared_or_listed_as_optional():
    declared = set(_requirement_lines(ROOT / "requirements.txt")) | set(_requirement_lines(ROOT / "requirements-gateway.txt"))
    undeclared = {name: where for name, where in _third_party_imports().items()
                  if _norm(IMPORT_TO_DIST.get(name, name)) not in declared and name not in OPTIONAL_IMPORTS}
    assert not undeclared, f"declare these in requirements.txt or list them in OPTIONAL_IMPORTS: {undeclared}"


def test_optional_imports_stay_out_of_the_runtime_manifest():
    runtime = _requirement_lines(ROOT / "requirements.txt")
    for name in OPTIONAL_IMPORTS:
        assert _norm(name) not in runtime, f"{name} is declared now: remove it from OPTIONAL_IMPORTS"
