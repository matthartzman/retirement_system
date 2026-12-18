"""Item #330: data-conditional auto-off of features.

A feature declared ``auto_off_without_data`` switches itself off when a build starts while the
plan holds no data for it (``src/feature_auto_off.py``). Pinned here:

* the catalog half: which features take part, and that validate()'s rules hold for each;
* the rule: on + no data -> written off; on + data -> kept; off -> untouched; nothing to do ->
  nothing written (the plan's revision does not move);
* the read side is unchanged: an env override still decides above the stored switch;
* the server half: the config payload carries the flag and the warning the screens show.
"""
from __future__ import annotations

import pytest

from src import feature_auto_off as fao
from src import module_catalog as mc
from src.feature_entry_counts import entered_rows
from tests import plan_fixture as pf

AUTO_OFF = ["spending_tracker_ytd", "education_funding_529", "equity_compensation",
            "rental_property_income"]


def test_the_auto_off_features_are_the_ones_with_a_data_location_of_their_own():
    assert mc.auto_off_keys() == AUTO_OFF
    # Existing Life Insurance stays out on purpose: its section holds every policy type.
    assert not mc.CATALOG["existing_life_insurance"].auto_off_without_data


@pytest.mark.parametrize("key", AUTO_OFF)
def test_each_auto_off_feature_has_a_switch_of_its_own_and_nothing_needs_it(key):
    m = mc.CATALOG[key]
    assert m.optional and m.gate_kind == mc.GATE_MODULE_TOGGLE
    assert not m.gated_by and not m.gated_by_any_flag
    needed = {d for other in mc.CATALOG.values() for d in mc.prerequisite_outputs(other.key)}
    assert key not in needed


def test_the_tracker_owns_the_actual_spending_step():
    assert mc.step_gate_map()["actual_spending"] == "spending_tracker_ytd"


@pytest.fixture()
def plan(tmp_path):
    return pf.make_plan(tmp_path)


def _clear_data(store, key):
    if key == "rental_property_income":
        assert store.rental.count() == 0  # the frozen sample stores no rental property
    elif key == "spending_tracker_ytd":
        store.dataset("ytd_transactions").replace_all([])
    else:
        for section in mc.CATALOG[key].csv_sections:
            for row in store.rows(section):
                store.set_row(row["row_id"], value="")
    assert entered_rows(store, key) == 0


@pytest.mark.parametrize("key", AUTO_OFF)
def test_on_with_no_data_is_switched_off(plan, key):
    with plan.store() as store:
        _clear_data(store, key)
        mc.set_feature(store, key, True)
        assert key in fao.features_to_turn_off(store)
        turned = fao.apply_auto_off(store)
        assert key in turned
        assert mc.stored_switch(store, key) is False
        assert mc.feature_enabled(store, key) is False


@pytest.mark.parametrize("key", [k for k in AUTO_OFF if k != "rental_property_income"])
def test_on_with_data_is_kept(plan, key):
    with plan.store() as store:
        assert entered_rows(store, key) > 0  # the frozen sample holds data for each of these
        mc.set_feature(store, key, True)
        assert key not in fao.apply_auto_off(store)
        assert mc.stored_switch(store, key) is True


def test_off_is_untouched_and_nothing_to_do_writes_nothing(plan):
    with plan.store() as store:
        for key in AUTO_OFF:
            mc.set_feature(store, key, False)
        before = store.revision()
        assert fao.features_to_turn_off(store) == []
        assert fao.apply_auto_off(store) == []
        assert store.revision() == before


def test_turning_back_on_is_never_undone_before_a_build(plan):
    """The check runs only when a build starts: a switch turned on stays on until then."""
    with plan.store() as store:
        _clear_data(store, "equity_compensation")
        mc.set_feature(store, "equity_compensation", True)
        fao.apply_auto_off(store)
        mc.set_feature(store, "equity_compensation", True)  # the household turns it on again
        assert mc.feature_enabled(store, "equity_compensation") is True


def test_an_env_override_still_decides_above_the_stored_switch(plan, monkeypatch):
    with plan.store() as store:
        _clear_data(store, "equity_compensation")
        mc.set_feature(store, "equity_compensation", True)
        fao.apply_auto_off(store)
        monkeypatch.setenv("RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES", "equity_compensation")
        assert mc.feature_enabled(store, "equity_compensation") is True


def test_ytd_rows_are_counted_for_the_tracker(plan):
    with plan.store() as store:
        assert entered_rows(store, "spending_tracker_ytd") == len(store.dataset("ytd_transactions").rows()) > 0


def test_the_config_payload_carries_the_flag_and_the_warning():
    from src.server_services.config_service import ConfigService
    tax = ConfigService._module_taxonomy()
    assert tax["auto_off_warning"] == mc.AUTO_OFF_WARNING and "{name}" in tax["auto_off_warning"]
    flagged = sorted(k for k, meta in tax["modules"].items() if meta["auto_off_without_data"])
    assert flagged == sorted(AUTO_OFF)


# ── the build start: the one place the rule runs ─────────────────────────────

@pytest.fixture
def server_plan(tmp_path, monkeypatch):
    from src.server import workbook_routes
    plan = pf.make_plan(tmp_path / "ws")
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    monkeypatch.delenv("RETIREMENT_SYSTEM_PLAN_DB", raising=False)
    # No real build: the route's background job is stubbed, the sweep before it is not.
    monkeypatch.setattr(workbook_routes, "_run_build_progress_job", lambda *a, **k: None)
    monkeypatch.setattr(workbook_routes, "_build_preflight_payload", lambda: {"blockers": []})
    return plan


def _start_build():
    from src.server import app
    resp = app.test_client().post("/api/build/start", headers={"X-User-Role": "admin"}, json={})
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def test_build_start_switches_off_a_feature_with_no_data_and_says_so(server_plan):
    with server_plan.store() as store:
        _clear_data(store, "equity_compensation")
        mc.set_feature(store, "equity_compensation", True)
    body = _start_build()
    assert body["auto_off"] == ["equity_compensation"]
    with server_plan.store() as store:
        assert mc.stored_switch(store, "equity_compensation") is False


def test_build_start_with_nothing_to_switch_off_leaves_the_plan_alone(server_plan):
    with server_plan.store() as store:
        for key in AUTO_OFF:
            if not entered_rows(store, key):
                mc.set_feature(store, key, False)
        before = store.revision()
    assert _start_build()["auto_off"] == []
    with server_plan.store() as store:
        assert store.revision() == before
