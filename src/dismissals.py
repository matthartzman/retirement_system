"""What the user chose to set aside ("Ignore this time", "Dismiss", "Mark as checked"), kept in the plan file.

Stored as JSON in ``plan_meta`` (no schema change): ``{kind: {key: ISO time}}``. A key names the exact thing set
aside (for example a row and its imported number), so it comes back when that thing changes.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Iterable

META_KEY = "attention.dismissed"
KINDS = ("reconcile", "tax", "import", "assumption")


def _all(store: Any) -> dict[str, dict[str, str]]:
    try:
        data = json.loads(store.get_meta(META_KEY) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def keys(store: Any, kind: str) -> set[str]:
    return set(_all(store).get(kind) or {})


def add(store: Any, kind: str, new: Iterable[str]) -> None:
    data = _all(store)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data.setdefault(kind, {}).update({str(k): stamp for k in new})
    store.set_meta(META_KEY, json.dumps(data, sort_keys=True))


def clear(store: Any, kind: str) -> None:
    data = _all(store)
    if data.pop(kind, None) is not None:
        store.set_meta(META_KEY, json.dumps(data, sort_keys=True))


def reconcile_key(row_id: str, value: Any) -> str:
    """One imported number on one row: ``setup:Family Checking@13894.27``."""
    return f"{row_id}@{float(value or 0):.2f}"
