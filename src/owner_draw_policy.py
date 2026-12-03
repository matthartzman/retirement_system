"""Which accounts of one tax type are drawn first (owner draw selection).

The withdrawal cascade fixes how many dollars each tax type must raise; this
module only decides the split between accounts of that type. It returns a
``rank`` mapping (account id -> tier, lower drains first) that
``engine_kernels.draw_across_accounts`` consumes. An empty mapping means the
historical pro-rata split. Nothing here changes an amount.
"""
from __future__ import annotations

from typing import Dict, Mapping


def priority_rank(c: Mapping, tax_type: str) -> Dict[str, int]:
    """Rank from the user's ``account_draw_priority`` for one tax type.

    Only ids of ``tax_type`` that carry a priority appear; unknown ids are
    dropped. ``{}`` means the user fixed nothing for this type.
    """
    priority = c.get('account_draw_priority') if c else None
    if not priority:
        return {}
    ids = {a.get('id') for a in (c.get('account_registry') or []) if a.get('tax') == tax_type}
    return {aid: int(p) for aid, p in priority.items() if aid in ids}
