"""Copy lint for user-visible help and notice text (system review 2026-11-28, section 8.3 item 6; W1-07).

Extends ``test_help_registry_length_and_abbreviations_regression.py`` (help pages only) to the curated
field help (``FIELD_GUIDANCE_OVERRIDES``) and the limitation notices. Three counts, each a ceiling
measured on 2026-11-28 that can only fall (lower it in the change that improves the text):

* snake_case identifiers shown to people;
* abbreviations that are neither in the glossary nor spelled out next to them;
* entries above a reading grade of 8 (Flesch-Kincaid, entries of eight words or more).

The Admin app and the Financial Insight app have no help registry yet; they join when Wave 2 adds one.
"""
from __future__ import annotations

import importlib
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is needed to read the help registry")

SNAKE_CEILING = 3
ABBREVIATION_CEILING = 62
GRADE_8_CEILING = 1156
SLOTS = ("summary", "whatFor", "connections", "options", "impact")
_SNAKE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_FIELD_TEXT = re.compile(r'(purpose|impact|consider):\s*"((?:[^"\\]|\\.)*)"')


def reading_grade(text: str) -> float:
    words = re.findall(r"[A-Za-z]+", text)
    if len(words) < 8:
        return 0.0
    sentences = max(1, len(re.findall(r"[.!?]+(?:\s|$)", text)))
    syllables = sum(max(1, len(re.findall(r"[aeiouy]+", w.lower())) - (1 if w.lower().endswith("e") and len(w) > 3 else 0))
                    for w in words)
    return 0.39 * len(words) / sentences + 11.8 * syllables / len(words) - 15.59


@pytest.fixture(scope="module")
def texts() -> dict[str, str]:
    import page_help_ledger as ledger

    out = {f"page:{pid}.{s}": str(rec.get(s, "")) for pid, rec in ledger.registry_records(ROOT).items() for s in SLOTS}
    from tests._decomp_dashboard import dashboard_js_text

    js = dashboard_js_text()
    start = js.index("const FIELD_GUIDANCE_OVERRIDES = {")
    key = None
    for line in js[start:js.index("\n};", start)].split("\n"):
        m = re.match(r'^  "?(\w+)"?: \{', line)
        if m:
            key = m.group(1)
        for slot, value in _FIELD_TEXT.findall(line):
            out[f"field:{key}.{slot}"] = value
    notices = importlib.import_module("src.limitation_notices")
    out.update({f"notice:{nid}": n.text for nid, n in notices.NOTICE_BY_ID.items()})
    return out


def _ratchet(name: str, hits: list[str], ceiling: int) -> None:
    assert len(hits) <= ceiling, f"{len(hits)} {name} (ceiling {ceiling}): {sorted(hits)[:25]}"
    assert len(hits) == ceiling, f"{name} improved: lower the ceiling from {ceiling} to {len(hits)}"


def test_no_new_snake_case_identifiers_in_visible_text(texts):
    _ratchet("texts with snake_case identifiers", [k for k, t in texts.items() if _SNAKE.search(t)], SNAKE_CEILING)


def test_no_new_undefined_abbreviations_in_field_help_or_notices(texts):
    from test_help_registry_length_and_abbreviations_regression import NOT_ABBREVIATIONS, _known_abbreviations

    known = _known_abbreviations() | NOT_ABBREVIATIONS
    bad = []
    for key, text in texts.items():
        for m in re.finditer(r"\b[A-Z][A-Z0-9]{1,}\b", text):
            abbr = m.group(0)
            if not (abbr in known or f"({abbr})" in text or f"{abbr} (" in text or f"{abbr})" in text):
                bad.append(key)
                break
    _ratchet("texts with undefined abbreviations", bad, ABBREVIATION_CEILING)


def test_reading_grade_ceiling(texts):
    _ratchet("texts above reading grade 8", [k for k, t in texts.items() if reading_grade(t) > 8], GRADE_8_CEILING)
