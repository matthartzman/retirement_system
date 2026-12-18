from __future__ import annotations

"""Lightweight typed API contract registry for high-value desktop endpoints.

The application still accepts normal Flask dictionaries at runtime.  These
schemas provide a small, dependency-free contract layer that can be imported by
route tests, documentation checks, and future refactors without introducing
pydantic or changing public payloads.
"""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type_name: str
    required: bool = False
    description: str = ""

    def accepts(self, value: Any) -> bool:
        if value is None:
            return not self.required
        if self.type_name == "any":
            return True
        if self.type_name == "str":
            return isinstance(value, str)
        if self.type_name == "bool":
            return isinstance(value, bool)
        if self.type_name == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if self.type_name == "int":
            return isinstance(value, int) and not isinstance(value, bool)
        if self.type_name == "list":
            return isinstance(value, list)
        if self.type_name == "dict":
            return isinstance(value, Mapping)
        return True


@dataclass(frozen=True)
class EndpointContract:
    route: str
    method: str
    schema: str
    request_fields: tuple[FieldSpec, ...] = field(default_factory=tuple)
    response_fields: tuple[FieldSpec, ...] = field(default_factory=tuple)
    notes: str = ""

    @property
    def key(self) -> str:
        return f"{self.method.upper()} {self.route}"


def _f(name: str, type_name: str, required: bool = False, description: str = "") -> FieldSpec:
    return FieldSpec(name=name, type_name=type_name, required=required, description=description)


CONTRACTS: tuple[EndpointContract, ...] = (
    EndpointContract(
        "/api/build/preflight", "GET", "build_preflight_v1",
        response_fields=(
            _f("success", "bool", True), _f("schema", "str", True), _f("readiness", "str", True),
            _f("blockers", "list", True), _f("warnings", "list", True), _f("recommendations", "list", True),
            _f("artifacts", "dict", True), _f("snapshot", "dict"), _f("pricing_mode", "str"),
            _f("limitation_notices", "list"),
        ),
        notes="Fast side-effect-free readiness contract before build.",
    ),
    EndpointContract(
        "/api/config/rows", "GET", "config_rows_v1",
        response_fields=(_f("rows", "list", True), _f("schema_count", "int")),
        notes="Canonical editable Plan Data row list.",
    ),
    EndpointContract(
        "/api/config/rows", "POST", "config_rows_update_v1",
        request_fields=(_f("rows", "list", True),),
        response_fields=(_f("success", "bool", True), _f("saved", "int"), _f("errors", "list")),
    ),
    EndpointContract(
        "/api/plan/tier", "POST", "plan_tier_v1",
        request_fields=(_f("tier", "str", True), _f("preview", "bool")),
        response_fields=(
            _f("success", "bool", True), _f("preview", "bool", True), _f("tier", "str", True),
            _f("turn_on", "list", True), _f("turn_off", "list", True), _f("engine_ignored", "list", True),
            _f("unchanged", "bool", True), _f("current", "dict"), _f("profile", "dict"), _f("revision", "str"),
        ),
        notes="WP5.1: pick the plan tier (writes the tier row and the switches in one edit); preview=true is a dry run.",
    ),
    EndpointContract(
        "/api/plan/feature", "POST", "plan_feature_v1",
        request_fields=(_f("key", "str", True), _f("on", "bool", True)),
        response_fields=(_f("success", "bool", True), _f("key", "str"), _f("on", "bool"), _f("profile", "dict"), _f("revision", "str")),
        notes="WP5.1: override one feature switch (module_catalog.set_feature).",
    ),
    EndpointContract(
        "/api/plan/interview", "GET", "plan_interview_questions_v1",
        response_fields=(_f("success", "bool", True), _f("questions", "list", True)),
        notes="WP5.3: the interview questions.",
    ),
    EndpointContract(
        "/api/plan/interview", "POST", "plan_interview_v1",
        request_fields=(_f("answers", "dict", True), _f("apply", "bool")),
        response_fields=(
            _f("success", "bool", True), _f("applied", "bool", True), _f("tier", "str", True),
            _f("extra_on", "list", True), _f("reasons", "list", True), _f("change", "dict", True),
            _f("profile", "dict"), _f("revision", "str"),
        ),
        notes="WP5.3: suggest a tier and switches from the answers; apply=true writes them in one edit.",
    ),
    EndpointContract(
        "/api/rental/properties", "GET", "rental_properties_v1",
        response_fields=(
            _f("success", "bool", True), _f("enabled", "bool", True), _f("count", "int", True),
            _f("properties", "list", True), _f("table", "list", True), _f("warnings", "list", True),
            _f("estimate", "dict", True), _f("summary", "dict"), _f("home", "dict", True),
            _f("field_tiers", "dict", True), _f("max_properties", "int", True),
        ),
        notes="WP12.6: stored rental properties plus the page's estimate (query year, magi); an estimate, not the last build.",
    ),
    EndpointContract(
        "/api/rental/property", "POST", "rental_property_save_v1",
        request_fields=(_f("property", "dict", True), _f("original_name", "str")),
        response_fields=(_f("success", "bool", True), _f("count", "int"), _f("revision", "str"), _f("property", "dict"), _f("error", "str")),
        notes="WP12.6: add or replace one property (unknown keys dropped, validated by parse_rental_properties).",
    ),
    EndpointContract(
        "/api/spending/model", "GET", "spending_model_v1",
        response_fields=(_f("success", "bool", True), _f("categories", "list"), _f("budget", "list"), _f("summary", "dict")),
    ),
    EndpointContract(
        "/api/holdings", "GET", "holdings_v1",
        response_fields=(_f("success", "bool", True), _f("rows", "list", True), _f("source", "str")),
    ),
    EndpointContract(
        "/api/detailed-results", "GET", "results_model_v10",
        response_fields=(_f("success", "bool", True), _f("sheets", "list"), _f("categories", "list"), _f("schema", "str")),
    ),
    EndpointContract(
        "/api/report-package", "GET", "report_package_v1",
        response_fields=(
            _f("success", "bool", True), _f("schema", "str", True), _f("build_id", "str"),
            _f("contracts", "dict", True), _f("artifacts", "list", True), _f("components", "dict", True),
            _f("summary", "dict"),
        ),
        notes="Canonical advisor report package manifest that treats workbook/PDF/dashboard as renderers of the versioned report bundle.",
    ),
    EndpointContract(
        "/api/ytd/transactions/preview", "POST", "import_preview_v1",
        request_fields=(_f("csv", "str"), _f("content", "str"), _f("filename", "str")),
        response_fields=(_f("success", "bool", True), _f("schema", "str", True), _f("row_count", "int"), _f("warnings", "list")),
    ),
    EndpointContract(
        "/api/holdings/preview", "POST", "import_preview_v1",
        request_fields=(_f("csv", "str"), _f("content", "str"), _f("filename", "str")),
        response_fields=(_f("success", "bool", True), _f("schema", "str", True), _f("row_count", "int"), _f("warnings", "list")),
    ),
    EndpointContract(
        "/api/prices/test-symbol/start", "POST", "price_symbol_test_job_start_v1",
        request_fields=(_f("symbol", "str", True),),
        response_fields=(_f("success", "bool", True), _f("job_id", "str"), _f("symbol", "str"), _f("status", "str")),
    ),
    EndpointContract(
        "/api/prices/test-symbol/status/<job_id>", "GET", "price_symbol_test_job_status_v1",
        response_fields=(_f("success", "bool", True), _f("job_id", "str"), _f("status", "str"), _f("result", "dict"), _f("steps", "list")),
    ),
    EndpointContract(
        "/api/housing/state-estimate", "POST", "housing_state_estimate_v1",
        request_fields=(
            _f("state", "str", True), _f("type", "str"), _f("city_type", "str"), _f("population_size", "int"),
            _f("bedrooms", "int"), _f("bathrooms", "float"), _f("property_type", "str"), _f("sqft_band", "str"),
            _f("built_within_years", "int"),
        ),
        response_fields=(_f("success", "bool", True), _f("schema", "str"), _f("estimate", "dict", True)),
    ),
    EndpointContract(
        "/api/housing/optimize", "POST", "housing_optimize_v2",
        request_fields=(
            _f("locations", "list", True), _f("move1_window", "dict", True), _f("move2_window", "dict"),
            _f("anchor_count", "int"), _f("no_dual_ownership", "bool"), _f("family_presence", "dict"),
            _f("objective", "str"), _f("move1_action", "str"), _f("move2_action", "str"),
            _f("move2_concurrent", "bool"), _f("chain_schedule_search", "bool"),
        ),
        response_fields=(
            _f("success", "bool", True), _f("schema", "str", True), _f("objective", "str", True),
            _f("recommendation", "dict"), _f("alternatives", "list", True), _f("candidates_evaluated", "int", True),
            _f("schedule_search", "dict"),
        ),
        notes="Grid search over sale/purchase year and candidate location for the household's next housing move(s); reuses the deterministic engine and Monte Carlo runner unmodified (documentation/archive/superpowers/specs/2026-09-09-housing-optimization-design.md).",
    ),
    EndpointContract(
        "/api/portfolio/drift", "GET", "portfolio_drift_v1",
        response_fields=(_f("success", "bool", True), _f("rows", "list", True), _f("stderr", "str")),
    ),
    EndpointContract(
        "/api/secrets", "POST", "secret_set_v1",
        request_fields=(_f("name", "str", True), _f("value", "str", True)),
        response_fields=(_f("success", "bool", True), _f("name", "str")),
    ),
    EndpointContract(
        "/api/status", "GET", "runtime_status_v1",
        response_fields=(_f("version", "str", True), _f("features", "dict", True), _f("encryption", "dict")),
    ),
    EndpointContract(
        "/api/plan/backups", "GET", "local_backup_scheduler_v1",
        response_fields=(_f("success", "bool", True), _f("policy", "dict", True), _f("backups", "list", True), _f("due", "bool")),
    ),
    EndpointContract(
        "/api/plan/snapshot/compare", "GET", "plan_snapshot_compare_v1",
        response_fields=(_f("success", "bool", True), _f("schema", "str", True), _f("database_matches", "bool", True), _f("snapshot_database", "dict"), _f("current_database", "dict")),
    ),
    EndpointContract(
        "/api/plan/snapshot/restore", "POST", "plan_snapshot_restore_v1",
        request_fields=(_f("confirm", "any", True), _f("build_id", "str")),
        response_fields=(_f("success", "bool", True), _f("schema", "str"), _f("active_database", "str"), _f("backup_database", "str")),
    ),


    EndpointContract(
        "/api/spending/budget", "GET", "spending_budget_v1",
        response_fields=(_f("success", "bool", True), _f("budget", "list", True)),
        notes="Unified category budget rows used by Spending Setup and Monthly Trajectory non-tax spending inputs.",
    ),
    EndpointContract(
        "/api/spending/budget", "POST", "spending_budget_update_v1",
        request_fields=(_f("budget", "any"), _f("rows", "list")),
        response_fields=(_f("success", "bool", True),),
        notes="Accepts legacy keyed budget dictionaries or canonical unified budget row arrays.",
    ),
    EndpointContract(
        "/api/spending/taxonomy", "GET", "spending_taxonomy_v1",
        response_fields=(_f("success", "bool", True), _f("taxonomy", "list", True), _f("flat", "dict", True)),
        notes="Tracking Type > Group > Category taxonomy contract; route adapter delegates to SpendingService.",
    ),
    EndpointContract(
        "/api/spending/summary", "GET", "spending_summary_v1",
        response_fields=(_f("success", "bool", True), _f("tracking_types", "list"), _f("year", "int")),
        notes="Taxonomy-aware current-year spending actuals/annualization summary.",
    ),

    EndpointContract(
        "/api/history", "GET", "build_history_v1",
        response_fields=(_f("items", "list"),),
        notes="Returns the local run-history array stored with report outputs; response body is the array for legacy UI compatibility.",
    ),
    EndpointContract(
        "/api/history", "POST", "build_history_append_v1",
        request_fields=(_f("entry", "dict"),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True), _f("path", "str")),
        notes="Appends one local build-history entry and retention-trims to the latest 50 entries.",
    ),

    EndpointContract(
        "/api/spending-adjustments", "GET", "spending_adjustments_v1",
        response_fields=(_f("success", "bool", True), _f("adjustments", "list", True)),
        notes="#335 Spending Model Adjustments table: category/ALL:<tracking type> step changes by year.",
    ),
    EndpointContract(
        "/api/spending-adjustments", "POST", "spending_adjustments_update_v1",
        request_fields=(_f("adjustments", "list", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/large-discretionary-expenses", "GET", "large_discretionary_expenses_v1",
        response_fields=(_f("success", "bool", True), _f("types", "list", True), _f("events", "list", True)),
        notes="Large discretionary expense events used by Travel/Large Discretionary workflow pages.",
    ),
    EndpointContract(
        "/api/large-discretionary-expenses", "POST", "large_discretionary_expenses_update_v1",
        request_fields=(_f("events", "list", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/forced-roth-conversions", "GET", "forced_roth_conversions_v1",
        response_fields=(_f("success", "bool", True), _f("accounts", "list", True), _f("conversions", "list", True)),
    ),
    EndpointContract(
        "/api/forced-roth-conversions", "POST", "forced_roth_conversions_update_v1",
        request_fields=(_f("conversions", "list", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/liquidity-buffers", "GET", "liquidity_buffers_v1",
        response_fields=(_f("success", "bool", True), _f("buffers", "list", True)),
    ),
    EndpointContract(
        "/api/liquidity-buffers", "POST", "liquidity_buffers_update_v1",
        request_fields=(_f("buffers", "list", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/home-sale-splits", "GET", "home_sale_splits_v1",
        response_fields=(_f("success", "bool", True), _f("splits", "list", True), _f("accounts", "list", True)),
    ),
    EndpointContract(
        "/api/home-sale-splits", "POST", "home_sale_splits_update_v1",
        request_fields=(_f("splits", "list", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/tax-assumptions", "GET", "tax_assumptions_v1",
        response_fields=(_f("success", "bool", True), _f("state", "str"), _f("levers", "list", True), _f("residency_periods", "list"), _f("law_table", "dict"), _f("limitation_notices", "list")),
    ),
    EndpointContract(
        "/api/tax-assumptions", "POST", "tax_assumptions_update_v1",
        request_fields=(_f("overrides", "dict", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/residency-schedule", "GET", "residency_schedule_v1",
        response_fields=(_f("success", "bool", True), _f("schedule", "list", True)),
    ),
    EndpointContract(
        "/api/residency-schedule", "POST", "residency_schedule_update_v1",
        request_fields=(_f("schedule", "list", True),),
        response_fields=(_f("success", "bool", True), _f("count", "int", True)),
    ),
    EndpointContract(
        "/api/insurance-policy/add", "POST", "insurance_policy_add_v1",
        request_fields=(_f("policy_type", "str"),),
        response_fields=(_f("success", "bool", True), _f("section", "str"), _f("message", "str")),
    ),
    EndpointContract(
        "/api/insurance-policy/delete", "POST", "insurance_policy_delete_v1",
        request_fields=(_f("subsection", "str", True),),
        response_fields=(_f("success", "bool", True), _f("section", "str"), _f("rows_removed", "int")),
    ),
    EndpointContract(
        "/api/life-illustration/seed", "POST", "life_illustration_seed_v1",
        request_fields=(_f("policy_key", "str", True), _f("years", "list", True)),
        response_fields=(_f("success", "bool", True), _f("seeded", "int"), _f("already_present", "int")),
        notes="#215: seeds $0 Cash Value/Death Benefit/Premium illustration rows for one Life policy.",
    ),
    EndpointContract(
        "/api/contracts", "GET", "api_contract_registry_v1",
        response_fields=(_f("success", "bool", True), _f("schema", "str", True), _f("contracts", "list", True), _f("route_manifest", "dict")),
        notes="Framework-neutral contract registry plus route ownership manifest for source-code reconciliation checks.",
    ),
    EndpointContract(
        "/api/glossary", "GET", "glossary_v1",
        response_fields=(_f("success", "bool", True), _f("schema", "str", True), _f("terms", "dict", True)),
        notes="Canonical financial/planning-term glossary (src/glossary.py) -- the single source of truth the front end merges over its local fallback and the workbook's Glossary sheet also renders from.",
    ),
    EndpointContract(
        "/api/plan/engine-assumptions", "GET", "system_config_rows_v1",
        response_fields=(_f("success", "bool", True), _f("path", "str", True), _f("rows", "list", True), _f("csv_content", "str")),
        notes="The plan's engine-knob rows (Plan assumptions pages and preview-first batch editing). Install-wide settings are the Admin app's /api/settings.",
    ),
    EndpointContract(
        "/api/plan/engine-assumptions", "POST", "system_config_rows_update_v1",
        request_fields=(_f("rows", "list"), _f("csv_content", "str")),
        response_fields=(_f("success", "bool", True), _f("path", "str", True), _f("change_event", "dict")),
        notes="Writes engine rows to the active plan; any install-wide row is refused with 400.",
    ),
)

CONTRACT_BY_KEY: dict[str, EndpointContract] = {c.key: c for c in CONTRACTS}


def contract_summary() -> list[dict[str, Any]]:
    return [
        {
            "route": c.route,
            "method": c.method,
            "schema": c.schema,
            "request_fields": [field.__dict__ for field in c.request_fields],
            "response_fields": [field.__dict__ for field in c.response_fields],
            "notes": c.notes,
        }
        for c in CONTRACTS
    ]


def validate_payload(method: str, route: str, payload: Mapping[str, Any], *, direction: str = "response") -> list[str]:
    """Return contract violations for a request or response payload."""
    contract = CONTRACT_BY_KEY.get(f"{method.upper()} {route}")
    if not contract:
        return [f"No contract registered for {method.upper()} {route}."]
    fields = contract.response_fields if direction == "response" else contract.request_fields
    errors: list[str] = []
    for spec in fields:
        present = spec.name in payload
        if spec.required and not present:
            errors.append(f"Missing required {direction} field: {spec.name}")
            continue
        if present and not spec.accepts(payload.get(spec.name)):
            errors.append(f"Field {spec.name} expected {spec.type_name}, got {type(payload.get(spec.name)).__name__}")
    if direction == "response" and contract.schema and payload.get("schema") and payload.get("schema") != contract.schema:
        errors.append(f"Schema mismatch: expected {contract.schema}, got {payload.get('schema')}")
    return errors
