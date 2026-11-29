from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from tests._decomp_dashboard import dashboard_js_text


def test_user_field_helper_no_longer_uses_label_equals_value_boilerplate():
    js = dashboard_js_text()
    forbidden = [
        "value the planner should use for this household",
        "is the ${friendlyGroup(row).toLowerCase()} value",
        "is the ",
    ]
    # System review 2026-11-28 (W2-02): the generic per-category definitions are gone; a field without
    # curated help (reference_src/field_help.json) shows its own schema description.
    assert "fieldDefaultMeaning" not in js
    assert "Describes a cash inflow the household expects to receive" not in js
    for phrase in forbidden[:2]:
        assert phrase not in js


def test_admin_setting_helper_has_meaningful_default_definitions():
    js = (ROOT / "frontend/js/settings_renderer.js").read_text(encoding="utf-8")
    assert "adminDefaultMeaning" in js
    assert "Controls how market values are obtained or reused" in js
    assert "Identifies a local file or adapter location" in js
    assert "Defines the value the next build" not in js
