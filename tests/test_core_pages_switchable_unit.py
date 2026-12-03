"""WP1.3: six formerly always-on pages are switchable, default on, rowless."""
import csv
from pathlib import Path

from src import module_catalog as mc

ROOT = Path(__file__).resolve().parent.parent
PAGE_GATES = {
    "estate": "estate_legacy_plan",
    "annuity_death_benefits": "insurance_inputs",
    "assets_home_cash": "reserve_requirements",
    "strategy_scenarios": "what_if_analysis",
    "strategy_workbench": "planning_workbench",
}


def test_pages_are_gated_by_their_features():
    gates = mc.step_gate_map()
    for step, key in PAGE_GATES.items():
        assert gates[step] == key


def test_new_features_default_on_with_no_csv_row():
    new = [k for k, m in mc.CATALOG.items() if not m.csv_row]
    assert sorted(new) == ["account_import", "draw_forecast", "insurance_inputs", "owner_draw_selection",
                           "planning_workbench", "rental_property_income", "reserve_requirements"]
    assert set(mc.rowless_defaults()) == set(new)
    # Rental Properties (WP12.2) and Owner Draw Selection are the rowless features that default off.
    for key in ("rental_property_income", "owner_draw_selection"):
        assert mc.rowless_defaults()[key] is False
        assert mc.feature_enabled({}, key) is False
        new.remove(key)
    shipped = ROOT / "input" / "demo" / "client_optional_functions.csv"
    with shipped.open(encoding="utf-8-sig", newline="") as fh:
        assert not ({r.get("label") for r in csv.DictReader(fh)} & set(new))
    for k in new:
        assert mc.feature_enabled({}, k) is True
        assert mc.feature_enabled({"opt": {}}, k) is True
        mc.get(k)  # validated
    mc.validate()


def test_set_feature_turns_them_off_in_memory():
    c = {}
    mc.set_feature(c, "planning_workbench", False)
    assert mc.feature_enabled(c, "planning_workbench") is False


def test_sheet_only_toggles_gate_their_optimize_sections():
    """WP1.4: HSA, Withdrawal Sequencing and Social Security sections follow
    the module switch that already owns their workbook sheet."""
    gates = mc.step_gate_map()
    assert gates["hsa_drawdown"] == "hsa_drawdown"
    assert gates["withdrawal_sequencing"] == "retirement_strategy"
    assert gates["social_security"] == "social_security_timing"
