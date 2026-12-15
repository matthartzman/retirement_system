"""The Monarch balance-import guards, shared by both stores (R1214 W1-01).

Two stores take the extractor's ``balances.csv``: Financial Insight's ``balance_store`` and the plan file's
``src.monarch_balances_import``. They used to carry separate copies of these rules, and a fix made in one missed
the other. The decisions live here once; each store keeps only its own reads and writes.

Standard library only: Financial Insight's ``balance_store`` imports it and runs under the extractor's tooling.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable, Mapping

MAX_ACCOUNT_DROP = 0.20  # reject a file with more than 20% fewer accounts than the last good import
Row = tuple[str, str, str, float]  # (iso date, account_key, account, balance)
# (old_key, new_key, matched_dates, old_key_dates)
Rename = tuple[str, str, int, int]


def date_rejection(latest: str, today: date, *, fresh: bool) -> str | None:
    """Why a batch whose newest row is dated ``latest`` must not be written, or None.

    A date after tomorrow is always refused: one such row becomes MAX(date), so every other account looks closed.
    ``today`` is the caller's clock (the plan's pinned date, or the real date for Financial Insight). A stale export (older than yesterday) is refused only for a ``fresh``
    export, not for a mirror of rows a plan already accepted."""
    newest = date.fromisoformat(latest)
    ceiling = today + timedelta(days=1)
    if newest > ceiling:
        return f"future-dated export: latest date {latest} is later than tomorrow ({ceiling})"
    if fresh and newest < today - timedelta(days=1):
        return f"stale export: latest date {latest} is older than yesterday ({today - timedelta(days=1)})"
    return None


def account_drop_rejection(previous_accounts: int | None, accounts: int) -> str | None:
    """Why an account count that fell more than 20% below the last accepted import must be refused, or None."""
    if previous_accounts and accounts < previous_accounts * (1 - MAX_ACCOUNT_DROP):
        return (f"account count fell from {previous_accounts} to {accounts} "
                f"(more than {int(MAX_ACCOUNT_DROP * 100)}% drop)")
    return None


def detect_renames(incoming: Mapping[str, Mapping[str, float]], stored: Mapping[str, Mapping[str, float]],
                   taken: Iterable[str] = ()) -> list[Rename]:
    """Old key -> new key for a Monarch rename. The export has no account id, so a rename arrives as a new key
    repeating a stored key's history (same dates and balances) while the old key is gone from the file.

    ``incoming`` is the batch's history by key, ``stored`` the history of keys the batch no longer contains, and
    ``taken`` the keys that already carry a match and so cannot be a rename target."""
    taken = set(taken)
    candidates = {k: v for k, v in incoming.items() if k not in taken}
    moves: list[Rename] = []
    for old, old_hist in stored.items():
        best, best_hits = None, 0
        for new, new_hist in candidates.items():
            hits = [d for d, b in old_hist.items() if d in new_hist and abs(new_hist[d] - b) < 0.005]
            if any(abs(old_hist[d]) >= 0.005 for d in hits) and len(hits) > best_hits:
                best, best_hits = new, len(hits)
        if best is None or best_hits < min(3, len(old_hist)) or best_hits < 0.8 * len(old_hist):
            continue
        candidates.pop(best)
        moves.append((old, best, best_hits, len(old_hist)))
    return moves


def split_renames(moves: Iterable[Rename]) -> tuple[list[tuple[str, str]], list[Rename]]:
    """``(automatic, held)``. A rename merge deletes the old key's history, so it is automatic only when the new
    key repeats every one of the old rows (nothing is lost). A partial match is held, never applied."""
    moves = list(moves)
    return [(o, n) for o, n, hit, total in moves if hit == total], [m for m in moves if m[2] != m[3]]
