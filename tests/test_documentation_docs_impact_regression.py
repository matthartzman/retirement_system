"""Docs impact on registry deltas (system review 2026-11-28, section 8.3 items 2 and 4; W1-07).

The branch is compared with ``origin/main`` (``tools/fast_gates.py`` fetches it first). Only registry
changes count, never paths in general: a nav step, route or launcher added, removed or renamed, a golden
pin moved, or reference data changed. Each maps to one document, which must change on the branch, and a
mapped living document must also bump its ``Last verified`` date. The escape is a commit on the branch
whose message carries ``Docs-Impact: <item> — <reason>`` naming that item. The map stays under ten rows.
"""
from __future__ import annotations

import os
import re
import subprocess
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTES = "documentation/reference/release_notes/"
LAUNCHER_DIRS = ["launchers/", "tools/launchers/"]

# item -> (documents that must change, living documents whose Last verified date must change)
IMPACT = {
    "nav-steps": (["README.md"], ["README.md"]),
    "routes": (["documentation/reference/API_ROUTES.md"], []),
    "launchers": (["documentation/OPERATIONS_RUNBOOK.md"], ["documentation/OPERATIONS_RUNBOOK.md"]),
    "golden-pins": ([NOTES], []),
    "reference-data": (["documentation/FINANCIAL_METHODS.md", NOTES], ["documentation/FINANCIAL_METHODS.md"]),
}


def _git(*args: str, check: bool = True) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          check=check).stdout


def _show(ref: str, path: str) -> str:
    return _git("show", f"{ref}:{path}", check=False)


def _nav_steps(ref: str) -> set[str]:
    text = _show(ref, "frontend/js/dashboard.js")
    start = text.find("const STEPS = [")
    block = text[start:text.find("\n];", start)] if start >= 0 else ""
    return set(re.findall(r'^    id: "([^"]+)"', block, re.M))


def _routes(ref: str) -> set[str]:
    return set(re.findall(r'"(/[^"]*)"', _show(ref, "src/server/route_manifest.py")))


def _launchers(ref: str) -> set[str]:
    return {p for p in _git("ls-tree", "-r", "--name-only", ref, "--", *LAUNCHER_DIRS).split("\n") if p}


def _golden_pins(ref: str) -> set[str]:
    names = [p for p in _git("ls-tree", "-r", "--name-only", ref, "--", "tests").split("\n") if "golden" in p]
    return {f"{p}:{l.strip()}" for p in names for l in _show(ref, p).splitlines()
            if re.match(r"\s*PINNED_\w+\s*=", l)}


def registry_deltas(base: str, head: str) -> set[str]:
    deltas = set()
    for item, fn in (("nav-steps", _nav_steps), ("routes", _routes), ("launchers", _launchers),
                     ("golden-pins", _golden_pins)):
        if fn(base) != fn(head):
            deltas.add(item)
    if _git("diff", "--name-only", base, head, "--", "reference_src").strip():
        deltas.add("reference-data")
    return deltas


def _verified(ref: str, path: str) -> str:
    m = re.search(r"^Last verified: (\S+)", _show(ref, path), re.M)
    return m.group(1) if m else ""


def unmet(base: str, head: str) -> list[str]:
    changed = set(_git("diff", "--name-only", base, head).split("\n"))
    messages = _git("log", "--format=%B", f"{base}..{head}")
    waived = set(re.findall(r"^Docs-Impact:\s*([\w-]+)\s+\S", messages, re.M))
    problems = []
    for item in sorted(registry_deltas(base, head) - waived):
        docs, living = IMPACT[item]
        for doc in docs:
            if not any(c == doc or (doc.endswith("/") and c.startswith(doc)) for c in changed):
                problems.append(f"{item}: {doc} did not change")
        for doc in living:
            if _verified(base, doc) == _verified(head, doc):
                problems.append(f"{item}: {doc} Last verified date did not change")
    return problems


def test_impact_map_stays_small():
    assert len(IMPACT) < 10


def test_registry_deltas_on_this_branch_are_documented():
    # Nothing to compare in a checkout without origin/main history (a shallow CI checkout): warn, do not
    # skip (the skip ratchet forbids new skips). tools/fast_gates.py fetches origin/main, so it always runs.
    base = _git("merge-base", "HEAD", "origin/main", check=False).strip()
    if not base and os.environ.get("CI"):
        # A shallow CI checkout would pass while checking nothing; the CI jobs use fetch-depth: 0.
        pytest.fail("docs-impact check cannot run: no merge base with origin/main; check out with fetch-depth: 0")
    if not base:
        warnings.warn("docs-impact check not run: no merge base with origin/main", stacklevel=1)
        return
    problems = unmet(base, "HEAD")
    assert problems == [], ("update the mapped document, or add a commit message line "
                            "'Docs-Impact: <item> — <reason>':\n" + "\n".join(problems))
