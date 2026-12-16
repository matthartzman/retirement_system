"""W3-05 (R1214-UX-10): landmark structure of the planner and Financial Insight pages.

The planner's guided steps are a navigation landmark (they were a complementary <aside>). Financial Insight has one
<main> landmark that holds the notes, cards and views but not the title row and toolbar, with a skip link to it first
in the page. Its More button carries aria-expanded and aria-controls (a disclosure), not an ARIA menu.
Behaviour (Tab to the skip link, Escape returning focus to More) is checked in tests/e2e_gateway/insights.spec.js.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "frontend" / "index.html"
INSIGHT = ROOT / "financial_trends_reporter" / "frontend" / "index.html"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HEAD_TAGS = {"html", "head", "meta", "title", "link", "style", "body"}


class _Tree(HTMLParser):
    """Each element before the first script, in document order, as (tag, attrs, ancestor tags)."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.elements: list[tuple[str, dict, tuple[str, ...]]] = []
        self.done = False

    def handle_starttag(self, tag, attrs):
        if self.done or tag == "script":
            self.done = True
            return
        self.elements.append((tag, dict(attrs), tuple(self.stack)))
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.done and tag in self.stack:
            while self.stack.pop() != tag:
                pass


def _parse(path: Path):
    tree = _Tree()
    tree.feed(path.read_text(encoding="utf-8"))
    return tree.elements


def _by_id(elements, element_id):
    return next((tag, attrs, anc) for tag, attrs, anc in elements if attrs.get("id") == element_id)


def test_planner_steps_are_a_navigation_landmark():
    tag, attrs, _ = _by_id(_parse(PLANNER), "sideNav")
    assert (tag, attrs.get("aria-label")) == ("nav", "Guided steps")


def test_insight_has_one_main_landmark_reached_by_a_skip_link():
    elements = _parse(INSIGHT)
    first_tag, first_attrs, _ = next(e for e in elements if e[0] not in HEAD_TAGS)
    assert (first_tag, first_attrs.get("href"), first_attrs.get("class")) == ("a", "#fiMain", "skip-link")
    mains = [attrs for tag, attrs, _ in elements if tag == "main"]
    assert [(m.get("id"), m.get("tabindex")) for m in mains] == [("fiMain", "-1")]
    assert all("main" in _by_id(elements, i)[2] for i in ("workerNote", "updateError", "liveView", "projView"))
    assert not set(_by_id(elements, "scopeBar")[2]) & {"main"}   # the toolbar is what the link skips


def test_insight_more_button_is_a_disclosure_not_a_menu():
    elements = _parse(INSIGHT)
    _, btn, _ = _by_id(elements, "moreBtn")
    _, menu, _ = _by_id(elements, "moreMenu")
    assert (btn.get("aria-controls"), btn.get("aria-expanded"), btn.get("aria-haspopup")) == ("moreMenu", "false", None)
    assert menu.get("role") is None
