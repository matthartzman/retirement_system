"""Ticket 323: the module-gating contract #256 established for the Planning
Levers page's quick-nav buttons -- a module-gated destination must never be
offered while its module is off, checked uniformly through
stepGatedByOptionalModule() rather than one hand-picked conditional per
module -- migrates to the three Strategy screens (Optimize / Stress Test /
Scenarios) when the redesign removes the quick-nav hub they replace.

This file supersedes tests/test_planning_levers_module_gating.py, whose
LEVER_NAV_STEPS list and leverNavButton() helper both went away with the hub:
renderPlanningLevers() no longer needs quick-nav buttons of its own because
every one of its former destinations now has a real, permanent nav entry
(one of the three Strategy screens). The contract that test protected did not
disappear with the hub -- it moved onto strategySection()'s `gate` parameter,
asserted here against the same server-declared single source of truth
(module_catalog dashboard_step -> moduleGates.step_gates).
"""
import json
import subprocess
from pathlib import Path

from src.module_catalog import flag_gate_map, step_gate_map

ROOT = Path(__file__).resolve().parents[1]


def _section_registry() -> dict:
    """{section key: gate id} for every section the three Strategy screens render, read by running the real
    screen builders in the Node vm sandbox with renderStrategyScreen recording what it is handed."""
    loader = (ROOT / "tests" / "frontend" / "load_dashboard.mjs").resolve().as_uri()
    script = (
        "const { loadDashboardSandbox } = await import(process.argv[1]); const sb = loadDashboardSandbox();"
        "const seen = []; sb.renderStrategyScreen = (sections) => { seen.push(...sections); return ''; };"
        "sb.stepGatedByOptionalModule = () => false;"
        "sb.renderStrategyOptimize(); sb.renderStrategyStress(); sb.renderStrategyScenarios();"
        "process.stdout.write(JSON.stringify(seen.map((s) => [s.key, s.gate ?? null])));"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script, loader],
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=120).stdout
    return dict(json.loads(out))

# Every strategySection() call across the three screens, and the legacy step
# id its `gate` argument names -- None where the section is never gated. Must
# match dashboard_decomp_strategy_workspace.js's renderStrategyOptimize/
# renderStrategyStress/renderStrategyScenarios.
# #330 P8 / Q6 (W13): "roth_conversion" and "charitable_giving" are gone from
# this table because they are gone from the screens -- both became real Taxes
# nav steps, the way "heloc" did in W9. The step_gate_map() assertions below
# deliberately keep naming them: the gate declaration itself is unchanged, it
# is now read by visibleSteps() rather than by a strategySection() call.
SECTION_GATES = {
    "asset_allocation": None,
    "heloc": "heloc_strategy",
    # #330 §3.2 (Housing "Where to live"): the first gate id in this map
    # that is a Strategy SECTION and not also a nav step -- the panel owns no
    # input page of its own. See module_catalog's `dashboard_step` field note.
    "housing": "housing_location_search",
    "monte_carlo": "monte_carlo_options",
    "survivor": "survivor_stress",
    "ltc": "ltc_stress",
    "divorce": "divorce_options",
    "levers": None,
    "change_sets": "scenarios",
    "workbench": None,
}


def test_every_gated_section_names_the_key_step_gate_map_expects():
    """Cross-check against the real server-side gate map: every section whose
    gate is a legacy id that step_gate_map() says IS module-gated must
    resolve to the real optional module key -- catches a typo'd step id
    silently never gating."""
    gates = step_gate_map()
    registry = _section_registry()
    for section_key, legacy_id in SECTION_GATES.items():
        if legacy_id in gates:
            assert legacy_id in registry.values(), f"section {section_key!r} must gate on {legacy_id!r}"
    # At minimum, the modules #256 was originally filed about, plus every
    # other gate this redesign carries forward.
    assert gates.get("roth_conversion") == "roth_conversion_plan"
    assert gates.get("entity_charitable") == "charitable_giving"
    assert gates.get("monte_carlo_options") == "market_luck_stress_test"
    assert gates.get("survivor_stress") == "survivor_stress_test"
    assert gates.get("ltc_stress") == "long_term_care_stress"
    assert gates.get("divorce_options") == "divorce_qdro"
    assert gates.get("scenarios") == "what_if_analysis"
    assert gates.get("housing_location_search") == "housing_location_search"


def test_heloc_gates_through_a_declaration_not_a_hand_written_branch():
    # HELOC isn't a client_optional_functions.csv toggle -- it's a plan-data
    # feature flag (HELOC/Setup/heloc_enabled). #330 §5.3 (W6) unified the two
    # mechanisms at the point of USE: the catalog declares the flag's
    # (section, subsection, label) and flag_gate_map() serves it beside
    # step_gate_map(), so stepGatedByOptionalModule() no longer carries an
    # `if (stepId === "heloc_strategy")`. It is the SAME contract #256 fixed
    # for toggles, now covering flags too -- a second plan flag must need no
    # second branch.
    assert "heloc_strategy" not in step_gate_map()
    flag = flag_gate_map()["heloc_strategy"]
    assert flag["key"] == "heloc"
    assert flag["ref"] == ["HELOC", "Setup", "heloc_enabled"]
    assert flag["enable_label"] == "Enable HELOC Strategy"
