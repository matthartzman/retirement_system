"""Draw Forecast sheet (plan Phase 8).

Built only while the ``draw_forecast`` feature is on (the sheet is gated by its SHEET_REGISTRY
``module_key``). It writes the payload ``GET /api/draw-forecast`` returns
(``src.draw_forecast_payload``) for the build's own run, with the same sections as the page:
the monthly window, by year, this year so far and the limits. No figure is computed here.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from ..draw_forecast import LIMITATION_TEXT
from .workbook_common import (
    Alignment,
    BLUE,
    DGRAY,
    FMT_DOLLAR,
    FMT_YEAR,
    NAVY,
    WHITE,
    get_column_letter,
    section_title,
    write_cell,
    write_hdr,
)

SHEET = '41. Draw Forecast'
SPAN = 9
WIDTHS = (12, 16, 16, 28, 14, 60, 40, 40, 16)
NOT_AVAILABLE = "Not available"
MONTH_HEADERS = ("Month", "Cash at start", "Cash need", "Account", "Draw", "What to sell", "Why", "Flags",
                 "Cash at end")


def _note(ws, r: int, text: str, span: int = SPAN) -> int:
    write_cell(ws, r, 1, text, fg='595959', border=False)
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=span)
    ws.cell(row=r, column=1).alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)
    ws.row_dimensions[r].height = 15 * (len(text) // 190 + 1)
    return r + 1


def _headers(ws, r: int, headers: Sequence[str]) -> int:
    for i, h in enumerate(headers):
        write_hdr(ws, r, 1 + i, h, DGRAY, WHITE, size=9)
    ws.row_dimensions[r].height = 30
    return r + 1


def _row(ws, r: int, values: Sequence[Any], *, money: Sequence[int] = (), year: bool = False) -> int:
    for i, v in enumerate(values):
        fmt = FMT_DOLLAR if i in money and isinstance(v, (int, float)) else FMT_YEAR if year and i == 0 else None
        write_cell(ws, r, 1 + i, v, fmt=fmt)
        ws.cell(row=r, column=1 + i).alignment = Alignment(
            horizontal='right' if fmt == FMT_DOLLAR else 'left', vertical='top', wrap_text=True)
    return r + 1


def _money(v: Any) -> str:
    return f"${float(v or 0):,.0f}"


def _asset(a: Mapping[str, Any]) -> str:
    """One line of "What to sell", worded as the page words it."""
    text = str(a.get("symbol") or a.get("asset_class") or "")
    if a.get("purchase_date"):
        text += f" (lot of {a['purchase_date']})"
    text += f": {_money(a.get('amount'))}"
    if a.get("est_shares"):
        text += f", about {a['est_shares']} shares"
    elif a.get("fraction_of_lot"):
        text += f", about {a['fraction_of_lot']:.0%} of the lot"
    if a.get("purchase_date") and a.get("est_gain") is not None:
        g = a['est_gain']
        text += f", {'loss' if g < -0.5 else 'gain'} {_money(abs(g) if g < -0.5 else g)} ({'long-term' if a.get('long_term') else 'short-term'})"
    return text


def _why(x: Mapping[str, Any]) -> str:
    return "\n".join(t for t in (x.get("reason"), x.get("trigger_reason")) if t)


def _who(o: Mapping[str, Any]) -> str:
    return o.get("account") or "All taxable accounts"


def _month_lines(m: Mapping[str, Any]) -> list[tuple[Any, Any, str, str, str]]:
    """``(account, amount, what to sell, why, flags)`` for each line of a month."""
    flags = lambda x: "\n".join(x.get("flags") or [])  # noqa: E731
    out = [(d["account"], d["amount"], "\n".join(map(_asset, d.get("assets") or [])) or NOT_AVAILABLE, _why(d),
            flags(d)) for d in m.get("draws") or []]
    out += [("Not covered", u["amount"], "", _why(u), flags(u)) for u in m.get("unfunded") or []]
    out += [(_who(o), o.get("amount"), "Not a draw", _why(o), flags(o)) for o in m.get("other") or []]
    return out or [("No draw", None, "", "", "")]


def _months_section(ws, r: int, payload: Mapping[str, Any]) -> int:
    n = payload["settings"]["window_months"]
    section_title(ws, r, f"A. NEXT {n} MONTHS", SPAN, bg=NAVY); r += 1
    r = _headers(ws, r, MONTH_HEADERS)
    for m in payload["months"]:
        lines = _month_lines(m)
        for i, (account, amount, sell, why, flags) in enumerate(lines):
            cash = (m["cash_start"], m["need"]) if i == 0 else (None, None)
            end = m["cash_end"] if i == len(lines) - 1 else None
            r = _row(ws, r, [m["month"], *cash, account, amount, sell, why, flags, end], money=(1, 2, 4, 8))
            ws.row_dimensions[r - 1].height = 15 * max(t.count("\n") + 1 for t in (sell, why, flags))
    return r + 1


def _years_section(ws, r: int, years: Sequence[Mapping[str, Any]]) -> int:
    accounts = list(dict.fromkeys(a for y in years for a in y["by_account"]))
    headers = ["Year", "Basis", *accounts, "Tax-advantaged, by asset class", "Realized gain (taxable)",
               "Not covered", "Other planned moves"]
    section_title(ws, r, "B. BY YEAR", max(SPAN, len(headers)), bg=NAVY); r += 1
    r = _note(ws, r, "Years past the monthly window are estimates.")
    r = _headers(ws, r, headers)
    n = len(accounts)
    for y in years:
        classes = ", ".join(f"{k} {_money(v)}" for k, v in (y.get("by_asset_class") or {}).items()) or "None"
        other = "\n".join(f"{o.get('reason')}: {_money(o.get('amount'))} ({_who(o)})"
                          for o in y.get("other") or []) or "None"
        r = _row(ws, r, [y["year"], "Estimate" if y["estimate"] else "Scheduled",
                         *[y["by_account"].get(a, 0.0) for a in accounts], classes, y["realized_gain"],
                         y.get("unfunded", 0.0), other],
                 money=(*range(2, 2 + n), 3 + n, 4 + n), year=True)
        ws.row_dimensions[r - 1].height = 15 * max(other.count("\n") + 1, len(classes) // 40 + 1)
    return r + 1


def _this_year_section(ws, r: int, current: Mapping[str, Any]) -> int:
    section_title(ws, r, "C. THIS YEAR SO FAR", SPAN, bg=NAVY); r += 1
    r = _headers(ws, r, ("Account", "Planned", "Withdrawn so far", "Remaining"))
    for account, planned in current["planned"].items():
        values = [account, planned]
        for key in ("withdrawn_ytd", "remaining"):
            block = current.get(key)
            values.append(NOT_AVAILABLE if block is None else block.get(account, 0.0))
        r = _row(ws, r, values, money=(1, 2, 3))
    return r + 1


def build_sheet_draw_forecast(ws, payload: Mapping[str, Any]) -> None:
    """Draw Forecast (sheet 41) from the ``draw_forecast_v1`` payload."""
    ws.sheet_view.showGridLines = False
    for i, width in enumerate(WIDTHS):
        ws.column_dimensions[get_column_letter(1 + i)].width = width
    section_title(ws, 1, "DRAW FORECAST", SPAN, bg=BLUE)
    r = _note(ws, 2, "When to draw, from which account and what to sell, laid over the engine's annual plan. "
                     "The Draw Forecast page shows the same result.")
    r = _note(ws, r, "Needs Reserve Requirements (its cash floor is the draw trigger), so that switch stays on "
                     "while Draw Forecast is on.")
    readiness = payload.get("readiness") or {}
    ready = bool(readiness.get("ready"))
    if ready:
        s = payload["settings"]
        r = _note(ws, r, f"As of {payload['as_of']}. Months scheduled: {s['window_months']}. Months of cash each "
                         f"draw covers: {s['cover_months']}. Reserve floor: {_money(s['floor'])}.")
    gaps = [*(readiness.get("missing") or []), *(readiness.get("degraded") or [])]
    if gaps:
        r += 1
        write_hdr(ws, r, 1, "Before you rely on this", NAVY, WHITE, span=SPAN); r += 1
        for item in gaps:
            r = _note(ws, r, item["message"])
    for text in payload.get("notices") or []:
        r = _note(ws, r, text)
    if not ready:
        return
    r += 1
    r = _months_section(ws, r, payload)
    r = _years_section(ws, r, payload["years"])
    r = _this_year_section(ws, r, payload["current_year"])
    section_title(ws, r, "D. LIMITS OF THIS FORECAST", SPAN, bg=NAVY); r += 1
    for key in payload.get("limitations") or []:
        r = _note(ws, r, LIMITATION_TEXT.get(key, key))
