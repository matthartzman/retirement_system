from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_planning_workbench_contract_helper_validates_shape():
    from src.planning_workbench import contract_example, validate_planning_case_v1

    payload = contract_example()
    ok, errors = validate_planning_case_v1(payload)
    assert ok is True
    assert errors == []
    assert payload["schema"] == "planning_case_v1"
    assert payload["source"] == "scenario"
    assert payload["run_type"] == "quick_compare"

    bad = {**payload, "source": "forecast", "overrides": {}}
    ok, errors = validate_planning_case_v1(bad)
    assert ok is False
    assert "source must be one of strategy, scenario, stress, manual" in errors
    assert "overrides must be a list" in errors


# The case store, adopt flow and Build Impact context are exercised by behaviour in
# tests/frontend/planning_workbench_cases.test.mjs; the retired-step redirects and the plan-independent gates in
# strategy_section_redirects.test.mjs and plan_independent_steps_render.test.mjs.


def test_docs_mark_consolidation_implemented():
    proposal = (ROOT / "documentation" / "archive" / "PLANNING_WORKBENCH_CONSOLIDATION_PROPOSAL.md").read_text(encoding="utf-8")
    contracts = (ROOT / "documentation" / "DESIGN.md").read_text(encoding="utf-8")

    assert "## Implementation Status" in proposal
    assert "Implemented in the Planning Workbench consolidation pass" in proposal
    assert "## `planning_case_v1` Browser-Local Contract" in contracts
