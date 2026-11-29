"""Curated field help: ``reference_src/field_help.json``, served with the plan rows.

Each entry is keyed by the field label in lower case, with a person number dropped
(``member_1_nickname`` -> ``member_nickname``), and holds ``purpose``, ``impact`` and ``consider``
(each optional). The planner's help panel shows them for the focused field. The file ships
beside ``src`` in the frozen executable (``retirement_planner.spec``).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FIELD_HELP_PATH = Path(__file__).resolve().parents[1] / "reference_src" / "field_help.json"
_PERSON = re.compile(r"^member_\d+_")


def field_help_key(label: str) -> str:
    """The lookup key for a row label: lower case, person number dropped."""
    return _PERSON.sub("member_", str(label or "").strip().lower())


@lru_cache(maxsize=1)
def field_help_entries() -> dict[str, dict[str, str]]:
    """Every curated entry, or ``{}`` when the file is missing (help then falls back to the
    schema description)."""
    try:
        data = json.loads(FIELD_HELP_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): {f: str(v) for f, v in entry.items()} for k, entry in data.items() if isinstance(entry, dict)}
