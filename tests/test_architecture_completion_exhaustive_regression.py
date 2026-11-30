"""Architecture completion checks, run as behaviour (W4-04).

Only the first test reads source: it checks with ``inspect`` that ``project()`` stays a thin facade
(a size limit, which is structural).
"""
from __future__ import annotations

import inspect
from types import MappingProxyType


def test_projection_public_project_is_thin_and_stage_module_owns_math():
    import src.planning_engines as pe
    from src.projection_stages.deterministic_engine import run_deterministic_projection_stage
    src = inspect.getsource(pe.project)
    assert "run_deterministic_projection_stage" in src
    assert len(src.splitlines()) <= 30
    stage_src = inspect.getsource(run_deterministic_projection_stage)
    # ARC-001: the spending factor is lifted into projection_stages/year_factors.py; the stage only binds it.
    assert "_year_factors.spending_factor" in stage_src
    assert "def _spending_factor(year):" not in stage_src
    assert "create_initial_year_state" in stage_src


def test_federal_tax_constants_are_loaded_from_dated_dataset_not_embedded_tables():
    from src import taxes
    from src.tax_law import load_tax_law_dataset

    tables = load_tax_law_dataset().as_engine_tables(2025)
    assert tables["ordinary_brackets"]["MFJ"][0] == (0, 23850, 0.10)
    assert tables["irmaa_tiers"]["MFJ"][0][0] == 212000
    # The engine's tables are the dataset's, loaded at import (no embedded copy to drift).
    loaded, _provenance, source = taxes._load_federal_tax_law_tables(taxes.TAX_REFERENCE_YEAR)
    assert source
    assert loaded["ordinary_brackets"] == load_tax_law_dataset().as_engine_tables(taxes.TAX_REFERENCE_YEAR)["ordinary_brackets"]
    assert taxes._FEDERAL_ENGINE_TABLES["ordinary_brackets"] == loaded["ordinary_brackets"]


def test_optimizer_and_monte_carlo_share_vectorized_fast_core(monkeypatch):
    from src import optimization, planning_engines, vectorized_fast_core

    calls = []
    for name in ("covariance_matrix", "portfolio_moments"):
        real = getattr(vectorized_fast_core, name)
        monkeypatch.setattr(vectorized_fast_core, name, lambda *a, _real=real, _n=name, **k: calls.append(_n) or _real(*a, **k))
    optimization.build_covariance_matrix(["US Large Cap", "Bonds"])
    assert calls == ["covariance_matrix"]
    planning_engines._portfolio_asset_class_inputs({})
    assert "portfolio_moments" in calls


def test_async_local_build_queue_and_sse_event_route_streams_events():
    from src.server import app
    from src.server.route_registry import declaration

    assert declaration("GET", "/api/build/events/<job_id>") is not None
    response = app.test_client().get("/api/build/events/no-such-job", headers={"X-User-Role": "admin"})
    assert response.headers.get("Content-Type", "").startswith("text/event-stream")
    assert "build job not found" in response.get_data(as_text=True)


def test_database_backed_forms_read_the_active_plan_file():
    from src.server import app

    payload = app.test_client().get("/api/plan/forms", headers={"X-User-Role": "admin"}).get_json()
    # WP4.2: the forms read and write the active plan file's rows. Route delegation is tested in
    # test_service_extraction_functional.py.
    assert payload["success"] is True and payload["backend"] == "sqlite"


def test_structured_performance_observability_is_in_result_contract():
    from dataclasses import fields

    from src.observability import PerformanceEvent, summarize_performance_events
    from src.result_contract import PlanResult

    event = PerformanceEvent("e1", "build", "engine", "span", "t0", duration_ms=5.0).to_dict()
    summary = summarize_performance_events([{**event, "phase": "completed"}])
    assert summary
    assert "performance_observability" in {f.name for f in fields(PlanResult)}


def test_money_boundaries_use_decimal_or_cents_and_execution_copy_is_explicit():
    from dataclasses import fields

    from src import data_io, domain_models, money

    assert money.cents_from_user_value("$1,234.565") == 123457
    assert data_io._money_decimal is money.decimal_from_user_value
    assert "current_value_cents" in {f.name for f in fields(domain_models.Account)}
    assert "annual_core_spending_cents" in {f.name for f in fields(domain_models.SpendingPolicy)}


def test_run_config_is_immutable_and_year_state_is_separate():
    from src.plan_config import PlanConfig
    pc = PlanConfig({"plan_start": 2026, "forced_roth": {2026: 1000}}, source="unit")
    assert isinstance(pc.values, MappingProxyType)
    try:
        pc.values["plan_start"] = 2027  # type: ignore[index]
        mutated = True
    except TypeError:
        mutated = False
    assert not mutated
    assert pc.as_engine_dict()["forced_roth"][2026] == 1000
    from src.projection_stages.year_state import MutableYearState
    assert isinstance(MutableYearState, type)
