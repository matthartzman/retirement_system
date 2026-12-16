"""W3-04 (R1214-UX-07): in the build and update overlays only the state line is a live region.

The elapsed timer and percent text change every second; inside a live region a screen reader would announce them
over and over for the whole run.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def _is_live(attrs: dict) -> bool:
    return attrs.get("role") in ("status", "alert", "log", "timer", "marquee") or attrs.get("aria-live", "off") != "off"


class _LiveAncestry(HTMLParser):
    """Record, for each element with an id or class, whether it or an ancestor is a live region."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[bool] = []
        self.live_by_key: dict[str, bool] = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        live = (self.stack[-1] if self.stack else False) or _is_live(a)
        for key in [f"#{a['id']}"] if a.get("id") else []:
            self.live_by_key[key] = live
        for cls in (a.get("class") or "").split():
            self.live_by_key.setdefault(f".{cls}", live)
        if tag not in VOID:
            self.stack.append(live)

    def handle_endtag(self, tag):
        if tag not in VOID and self.stack:
            self.stack.pop()


def _live_map(rel: str) -> dict[str, bool]:
    parser = _LiveAncestry()
    parser.feed((ROOT / rel).read_text(encoding="utf-8"))
    return parser.live_by_key


@pytest.mark.parametrize("rel, title, ticking", [
    ("frontend/index.html", "#buildOverlayTitle", ("#buildOverlayDetail", "#buildOverlayPct")),
    ("financial_trends_reporter/frontend/index.html", ".update-title", ("#updateOverlayDetail", "#updateOverlayAvg")),
])
def test_timer_is_outside_every_live_region_and_the_title_is_live(rel, title, ticking):
    live = _live_map(rel)
    assert live[title], f"{title} should announce state changes"
    for key in ticking:
        assert live[key] is False, f"{key} changes every second and must be outside every live region"
