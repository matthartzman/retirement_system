"""Structural checks for the roadmap overlay (dashboard_source_truth_banners.js).

What the overlay renders, its shortcuts and its helpers are tested by running it in a vm sandbox:
tests/frontend/roadmap_overlay_banners.test.mjs. What stays here is structural, with no behaviour to
run: the page loads the overlay, its stylesheet styles the label it inserts, and the design doc names
the restore contract.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_index_loads_modular_overlay_and_manifest():
    html = read("frontend/index.html")
    assert "js/modules/phase3_module_manifest.js" in html
    assert "js/dashboard_source_truth_banners.js" in html


def test_css_and_docs_record_roadmap_steps_1_11():
    css = read("frontend/css/dashboard.css")
    api = read("documentation/DESIGN.md")
    assert "source-truth-label" in css
    assert "plan_snapshot_restore_v1" in api
