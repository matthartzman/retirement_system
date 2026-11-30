"""Hash-locked requirements: every lock is hashed, matches its human-edited inputs, and is what CI installs.

Regenerate the locks with ``py -3.14 tools/lock_requirements.py`` (documentation/CONTRIBUTING.md,
"Hash-locked requirements") whenever an input file changes.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import lock_requirements  # noqa: E402

PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)")


def _pins(lock: Path) -> dict[str, tuple[str, int]]:
    """name -> (version, number of --hash lines)."""
    pins: dict[str, tuple[str, int]] = {}
    current = None
    for line in lock.read_text(encoding="utf-8").splitlines():
        m = PIN_RE.match(line)
        if m:
            current = canonicalize_name(m.group(1))
            pins[current] = (m.group(2), 0)
        elif current and line.strip().startswith("--hash=sha256:"):
            version, n = pins[current]
            pins[current] = (version, n + 1)
    return pins


def _requirements(path: Path) -> list[Requirement]:
    reqs = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            reqs.append(Requirement(line))
    return reqs


@pytest.mark.parametrize("lock_name", sorted(lock_requirements.LOCKS))
def test_every_lock_pin_is_hashed_and_satisfies_its_inputs(lock_name):
    lock = ROOT / lock_name
    assert lock.exists(), f"{lock_name} missing: run py -3.14 tools/lock_requirements.py"
    pins = _pins(lock)
    unhashed = [name for name, (_, n) in pins.items() if n == 0]
    assert not unhashed, f"{lock_name}: pins without --hash: {unhashed}"
    stale = []
    for input_name in lock_requirements.LOCKS[lock_name]:
        for req in _requirements(ROOT / input_name):
            pinned = pins.get(canonicalize_name(req.name))
            if pinned is None or not req.specifier.contains(pinned[0], prereleases=True):
                stale.append(f"{req} (lock has {pinned[0] if pinned else 'nothing'})")
    assert not stale, f"{lock_name} is stale against its inputs, re-run tools/lock_requirements.py: {stale}"


def test_the_locks_agree_on_shared_versions():
    seen: dict[str, tuple[str, str]] = {}
    clashes = []
    for lock_name in lock_requirements.LOCKS:
        for name, (version, _) in _pins(ROOT / lock_name).items():
            if name in seen and seen[name][0] != version:
                clashes.append(f"{name}: {seen[name][1]} has {seen[name][0]}, {lock_name} has {version}")
            seen.setdefault(name, (version, lock_name))
    assert not clashes


def test_workflows_install_python_packages_only_from_hash_locked_files():
    offenders = []
    for workflow in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for n, line in enumerate(workflow.read_text(encoding="utf-8").splitlines(), start=1):
            if re.search(r"\bpip install\b", line) and not re.search(
                    r"pip install --require-hashes --only-binary=:all: --no-binary=proxy-tools -r requirements[\w-]*\.lock\s*$", line):
                offenders.append(f"{workflow.name}:{n}: {line.strip()}")
    assert not offenders, "every CI pip install must use a hash-locked file:\n" + "\n".join(offenders)
