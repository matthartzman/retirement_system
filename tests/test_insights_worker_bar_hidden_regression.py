"""The Financial Insight worker bar (Planner / Share / Sign out) must stay hidden on the local page.

``.worker-bar`` sets ``display: inline-flex``, which beats the ``hidden`` attribute, so the bar showed beside
Exit on the owner's local page. A ``[hidden]`` rule must restore ``display: none``.
"""
import re
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "financial_trends_reporter" / "frontend" / "index.html"


def test_worker_bar_hidden_attribute_wins():
    html = PAGE.read_text(encoding="utf-8")
    assert re.search(r"\.worker-bar\s*\{[^}]*display:\s*inline-flex", html)  # the rule that caused it
    assert re.search(r"\.worker-bar\[hidden\]\s*\{\s*display:\s*none", html)
    assert re.search(r'<span id="workerBar" class="worker-bar" hidden>', html)
