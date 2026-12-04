"""Portfolio Draw Forecast: feature switch and dependency enforcement (design section 13).

``draw_forecast`` has a hard dependency on ``reserve_requirements`` (the cash floor that
triggers a draw) and soft dependencies on ``account_import`` and ``qcd_giving``.
``draw_forecast`` owns sheet 41; ``reserve_requirements`` owns no sheet, so these tests also guard
the resolver rule that sheetless modules take part in prerequisite auto-selection.
"""
import pytest

import src.module_catalog as mc

FEATURE = "draw_forecast"
HARD = "reserve_requirements"
SOFT = ("account_import", "qcd_giving")


@pytest.fixture(autouse=True)
def _clear_force_env(monkeypatch):
    for var in (
        "RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES",
        "RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES",
        "RETIREMENT_SYSTEM_FORCE_ALL_MODULES",
    ):
        monkeypatch.delenv(var, raising=False)


def _cfg(**toggles):
    return {"opt": dict(toggles)}


def test_catalog_entry_shape():
    m = mc.CATALOG[FEATURE]
    assert m.optional and m.default_on and not m.csv_row
    assert m.dashboard_step == "draw_forecast"
    assert m.requires_outputs == (HARD,)
    assert not m.engine_participation
    assert m.sheet == "41. Draw Forecast"
    assert {dep for dep, _ in m.degrades_without} == set(SOFT)


def test_default_plan_has_the_feature_on():
    assert mc.feature_enabled({"opt": {}}, FEATURE) is True


def test_hard_dependency_is_auto_enabled_while_feature_is_on():
    c = _cfg(**{FEATURE: True, HARD: False})
    assert mc.feature_enabled(c, HARD) is True
    assert HARD in mc.effective_enabled_modules(c)


def test_status_reports_required_by():
    st = mc.module_status(_cfg(**{FEATURE: True, HARD: False}))
    assert st[HARD]["enabled"] is True
    assert st[HARD]["auto_enabled"] is True
    assert st[HARD]["required_by"] == [FEATURE]
    assert st[FEATURE]["enabled"] is True


def test_hard_dependency_follows_its_own_switch_when_feature_is_off():
    c = _cfg(**{FEATURE: False, HARD: False})
    assert mc.feature_enabled(c, FEATURE) is False
    assert mc.feature_enabled(c, HARD) is False
    st = mc.module_status(c)
    assert st[HARD]["required_by"] == []
    assert st[HARD]["auto_enabled"] is False


def test_hard_dependency_on_by_itself_stays_on_when_feature_is_off():
    c = _cfg(**{FEATURE: False, HARD: True})
    assert mc.feature_enabled(c, HARD) is True


@pytest.mark.parametrize("soft", SOFT)
def test_soft_dependents_names_the_feature(soft):
    names = [module for module, _loses in mc.soft_dependents(soft)]
    assert FEATURE in names
    loses = dict(mc.soft_dependents(soft))[FEATURE]
    assert loses.strip()


def test_soft_dependency_never_auto_enables(monkeypatch):
    c = _cfg(**{FEATURE: True, "account_import": False})
    assert mc.feature_enabled(c, "account_import") is False


def test_force_disable_of_the_feature_wins(monkeypatch):
    monkeypatch.setenv("RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", FEATURE)
    c = _cfg(**{FEATURE: True, HARD: False})
    assert mc.feature_enabled(c, FEATURE) is False
    # With the feature forced off, nothing requires the floor any more.
    assert mc.feature_enabled(c, HARD) is False


def test_force_disable_of_the_requirement_wins_over_the_dependency(monkeypatch):
    monkeypatch.setenv("RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", HARD)
    c = _cfg(**{FEATURE: True})
    assert mc.feature_enabled(c, HARD) is False
