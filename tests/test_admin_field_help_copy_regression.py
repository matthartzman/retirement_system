"""Plain-language field help in the Admin app (system review 2026-11-28, W2-07, decision D3: plain everywhere).

The note shown beside each install-wide setting in the Admin app is the ``notes`` cell of
``src/system_config.SYSTEM_DEFAULTS``. Like the Admin area help (tests/frontend/app_help_copy.test.mjs), every note
reads at grade 8 or below (the same Flesch-Kincaid estimate) and shows no internal names: no snake_case
identifiers, file paths or module names.
"""
from __future__ import annotations

import re

from src.system_config import SYSTEM_DEFAULTS


def _grade(text: str) -> float:
    words = re.findall(r"[A-Za-z]+", text)
    if len(words) < 8:
        return 0.0
    sentences = max(1, len(re.findall(r"[.!?]+(\s|$)", text)))
    syllables = sum(max(1, len(re.findall(r"[aeiouy]+", w.lower())) - (1 if w.lower().endswith("e") and len(w) > 3 else 0))
                    for w in words)
    return 0.39 * (len(words) / sentences) + 11.8 * (syllables / len(words)) - 15.59


def test_every_setting_has_a_note():
    assert [r[2] for r in SYSTEM_DEFAULTS if not r[5].strip()] == []


def test_notes_read_at_grade_8_or_below():
    hard = [f"{r[2]} ({_grade(r[5]):.1f})" for r in SYSTEM_DEFAULTS if _grade(r[5]) > 8]
    assert hard == []


def test_notes_show_no_internal_names():
    internal = re.compile(r"\b[a-z]+_[a-z_]+\b|[\w.]+\.(?:py|db|rpx|csv)\b|\bsrc/|\bsqlite\b", re.I)
    assert [(r[2], internal.search(r[5]).group(0)) for r in SYSTEM_DEFAULTS if internal.search(r[5])] == []
