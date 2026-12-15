"""The offline HTML dashboard renders account names, state and notices as text, never as markup or script (W2-17)."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from src.reporting.dashboard import _chart_dashboard_html, build_html_dashboard

EVIL = "</script><b>x"


def _workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "8. Charts Dashboard"
    for r, year in enumerate(range(2026, 2031), start=5):
        ws.cell(r, 1, year)
        for c in range(2, 37):
            ws.cell(r, c, (r - 4) * 10000 + c * 1000)
    wb.save(path)


def _render(tmp_path, **plan):
    xlsx, out = tmp_path / "w.xlsx", tmp_path / "dash.out"
    _workbook(xlsx)
    c = {"positions": {}, "state": "IL", "plan_start": 2026, "plan_end": 2030, **plan}
    build_html_dashboard(xlsx, out, rows=[], c=c)
    return out.read_text(encoding="utf-8")


def test_a_name_that_closes_the_script_tag_appears_only_as_escaped_text(tmp_path):
    html = _render(tmp_path, h_nick=EVIL, w_nick="A&B", h_ss_claim_age=67, w_ss_claim_age=70, state=EVIL)
    assert EVIL not in html
    assert "&lt;/script&gt;&lt;b&gt;x" in html
    assert "<b>x" not in html
    assert html.count("</script>") == html.count("<script")  # no extra, injected script terminator


def test_data_script_json_cannot_close_the_script_or_start_a_comment():
    kw = dict(years=[2026], nw_labels=["a</script>"], inc_labels=["<!--"], exp_labels=["x&y"], nw_ser={"a</script>": [1.0]},
              inc_ser={"<!--": [1.0]}, exp_ser={"x&y": [1.0]}, nw_colors=["#000"], inc_colors=["#000"], exp_colors=["#000"],
              holdings=[{"name": "</script><b>x"}], cf_ymax=1, c={"positions": {}, "state": "IL", "plan_start": 2026, "plan_end": 2030},
              today="2026-12-15", prices_str="A $1.00")
    html = _chart_dashboard_html(**kw)
    assert "a</script>" not in html and "<!--" not in html.split("const YEARS", 1)[1].split("</script>", 1)[0]
    assert "\\u003c/script\\u003e" in html


def test_a_value_that_looks_like_a_placeholder_is_not_substituted_again(tmp_path):
    html = _render(tmp_path, h_nick="__STATE__", state="IL")
    assert html.count("__STATE__") >= 1  # shown as the literal name, not replaced by the state
