"""Stale reports say why: the plan data changed, the app's calculation code changed, or both.

The build records the calculation-code fingerprint in its snapshot; preflight compares it with the code now."""
from pathlib import Path

import src.server.workbook_routes as workbook_routes
from src import calc_code_fingerprint as ccf
from src.build_snapshot import SNAPSHOT_SCHEMA
from tests.route_modules import patch_route_modules
from tests.test_build_preflight_contract import _meta, _plan_with_build


def _preflight(monkeypatch, tmp_path, *, state=None, built_code="", now_code="CODE-NOW"):
    output = tmp_path / "output"
    output.mkdir(parents=True, exist_ok=True)
    snapshot = {"schema": SNAPSHOT_SCHEMA, "artifacts": [{"file": "retirement_plan.xlsx", "sha256": "abc"}]}
    if built_code:
        snapshot["calc_code"] = built_code
    _plan_with_build(tmp_path, monkeypatch, state=state, pricing={"pricing_mode": "LIVE"}, summary={"qc_result": "QC: pass"},
                     explorer={"schema": "m"}, package={"schema": "p"}, snapshot=snapshot)
    patch_route_modules(monkeypatch, "_workspace_output", lambda: output)
    patch_route_modules(monkeypatch, "_file_meta", lambda p: _meta(Path(p), mtime=120))
    patch_route_modules(monkeypatch, "_csv_rows_payload", lambda: {"rows": []})
    patch_route_modules(monkeypatch, "_schema_validate_rows", lambda rows: [])
    monkeypatch.setattr("src.server_services.build_service.calc_code_fingerprint", lambda: now_code)
    return workbook_routes._build_preflight_payload()


def test_nothing_changed_is_current(monkeypatch, tmp_path):
    p = _preflight(monkeypatch, tmp_path, built_code="CODE-NOW")
    assert p["current"] is True and p["stale_because"] == {"plan": False, "app": False}


def test_a_plan_change_alone_is_the_plan(monkeypatch, tmp_path):
    p = _preflight(monkeypatch, tmp_path, state="an-older-plan-state", built_code="CODE-NOW")
    assert p["current"] is False and p["stale_because"] == {"plan": True, "app": False}


def test_a_code_change_alone_is_the_app(monkeypatch, tmp_path):
    p = _preflight(monkeypatch, tmp_path, built_code="CODE-THEN")
    assert p["current"] is False and p["stale_because"] == {"plan": False, "app": True}
    assert any("calculation code changed" in r for r in p["recommendations"])


def test_both_changed_says_both(monkeypatch, tmp_path):
    p = _preflight(monkeypatch, tmp_path, state="an-older-plan-state", built_code="CODE-THEN")
    assert p["stale_because"] == {"plan": True, "app": True}


def test_a_build_with_no_recorded_code_is_not_called_stale_for_the_app(monkeypatch, tmp_path):
    p = _preflight(monkeypatch, tmp_path, built_code="")
    assert p["stale_because"]["app"] is False and p["current"] is True


def test_fingerprint_is_stable_and_follows_calculation_code_contents(monkeypatch, tmp_path):
    src = tmp_path / "src"
    (src / "projection_stages").mkdir(parents=True)
    (src / "projection_stages" / "engine.py").write_text("x = 1\n", encoding="utf-8")
    (src / "core.py").write_text("y = 1\n", encoding="utf-8")
    (src / "ui_helper.py").write_text("z = 1\n", encoding="utf-8")  # not calculation code
    monkeypatch.setattr(ccf, "_SRC", src)
    monkeypatch.setitem(ccf._cache, "sig", None)
    first = ccf.calc_code_fingerprint()
    assert first == ccf.calc_code_fingerprint() and len(first) == 64
    (src / "ui_helper.py").write_text("z = 2\n", encoding="utf-8")
    assert ccf.calc_code_fingerprint() == first
    (src / "projection_stages" / "engine.py").write_text("x = 2\n", encoding="utf-8")
    assert ccf.calc_code_fingerprint() != first
