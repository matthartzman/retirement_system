"""The compact system-configuration editor's rows (W4-04: the two source-text tests that were here moved to
tests/frontend/admin_nav_structure.test.mjs, which runs the real admin.js and settings_renderer.js)."""


def test_system_config_contains_notes_for_compact_editor(tmp_path):
    # WP8.1: the editor rows are the app.db runtime settings plus the engine knobs of the plan.
    from src.server_services.admin_service import system_config_payload
    payload = system_config_payload(tmp_path / "app.db")
    rows = payload["rows"]
    assert rows[0] == ["section", "subsection", "label", "value", "units", "notes"]
    keys = {tuple(r[:3]) for r in rows[1:]}
    assert ("Market Pricing", "Holdings", "pricing_mode") in keys
    assert ("Rebalancing", "Optimization", "trade_optimizer_mode") in keys
    assert all(r[5] for r in rows[1:]), "every default row carries a note for the editor"
    assert "section,subsection,label,value,units,notes" in payload["csv_content"].splitlines()[0]
