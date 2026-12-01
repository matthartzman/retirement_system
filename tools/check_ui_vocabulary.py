#!/usr/bin/env python3
"""Refuse retired words in the planner's user-facing text (system review 2026-11-28, W2-08 step 1).

The planner uses one word for each idea:

* "Build" is the verb (the button that runs the projection is "Build"); "Rebuild" and "Build Reports" are retired.
* "Results" is the place where the output is read; "Results Explorer" is retired.
* "Scenario" is a what-if version of the plan; "planning case" and "Save Case" are retired.
* "plan" is the saved data; "Plan Data" is retired.

The terms are defined in the glossary (frontend/js/help_registry.js, GLOSSARY). This check reads every string
and template literal in frontend/js/*.js (comments are skipped by the tokenizer shared with
tools/extract_ui_prose.py) and the text of frontend/*.html, strips HTML tags so attribute values and action
names are not read as prose, and reports each retired word left.

    python tools/check_ui_vocabulary.py      # exit 1 and list the hits when any are found
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from extract_ui_prose import tokenize_literals  # noqa: E402

# Retired word -> the word to use instead.
RETIRED: dict[str, tuple[re.Pattern[str], str]] = {
    "Build Reports": (re.compile(r"\b[Bb]uild [Rr]eports\b"), "Build"),
    "Rebuild": (re.compile(r"\b[Rr]ebuild(?:s|ing)?\b"), "build again"),
    "Results Explorer": (re.compile(r"\bResults Explorer\b"), "Results"),
    "Plan Data": (re.compile(r"\bPlan Data\b"), "plan"),
    "planning case": (re.compile(r"\b[Pp]lanning [Cc]ases?\b"), "scenario"),
    "Save Case": (re.compile(r"\bSave (?:as )?[Cc]ase\b"), "Save Scenario"),
    # W2-08 step 2: a failure says what happened and what to do next, through showFailure()/failureText() in
    # frontend/js/dashboard_decomp_save_errors.js; an "Error: " + e.message string shows the raw error alone.
    "Error...": (re.compile(r"^\s*Error\b\s*[:.\w]"), "showFailure(what happened, what to do next, error)"),
}
_TAG = re.compile(r"<[^>]*>")
_SCRIPT_OR_STYLE = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)


def _visible(text: str) -> str:
    return _TAG.sub(" ", text)


def find_retired_words(text: str) -> list[str]:
    """The retired words in one piece of visible text."""
    visible = _visible(text)
    return [word for word, (pattern, _) in RETIRED.items() if pattern.search(visible)]


# Item 359: the third-party account import is generic, so its vendor's name is never shown, in the planner or in
# Financial Insights. Identifiers (monarch_value, renderMonarchReconciliation) are code, not prose, and are allowed.
VENDOR = re.compile(r"\bMonarch\b")


def _texts(root: Path, js: list[Path], pages: list[Path]):
    """(relative path, line, visible text) for each JS literal and each HTML line outside script/style."""
    for path in js:
        for lit in tokenize_literals(path.read_text(encoding="utf-8")):
            yield path.relative_to(root).as_posix(), lit.line, _visible(lit.text)
    for path in pages:
        source = _SCRIPT_OR_STYLE.sub("", path.read_text(encoding="utf-8"))
        for number, line in enumerate(source.splitlines(), start=1):
            yield path.relative_to(root).as_posix(), number, _visible(line)


def scan(root: Path = ROOT) -> list[str]:
    """Every hit as 'file:line: word -> use instead'."""
    hits: list[str] = []
    planner = (sorted((root / "frontend" / "js").glob("*.js")), sorted((root / "frontend").glob("*.html")))
    for rel, line, text in _texts(root, *planner):
        hits += [f"{rel}:{line}: {word} -> {RETIRED[word][1]}" for word in find_retired_words(text)]
    insights = root / "financial_trends_reporter" / "frontend"
    every_js = sorted((root / "frontend").rglob("*.js")) + sorted(insights.glob("*.js"))
    for rel, line, text in _texts(root, every_js, [root / "frontend" / "index.html", insights / "index.html"]):
        if VENDOR.search(text):
            hits.append(f"{rel}:{line}: the import vendor's name -> account import")
    return hits


def main() -> int:
    hits = scan()
    for hit in hits:
        print(hit)
    if hits:
        print(f"{len(hits)} retired word(s) in user-facing text; see tools/check_ui_vocabulary.py for the vocabulary.")
        return 1
    print("UI vocabulary: no retired words.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
