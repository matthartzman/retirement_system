from pathlib import Path

from src.api_contracts import CONTRACT_BY_KEY, validate_payload

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


# The batch editor itself (schema, preview-first, staged apply, the filter guard) is exercised by behaviour in
# tests/frontend/batch_assumption_edit.test.mjs.


def test_system_config_api_contracts_are_registered():
    keys = set(CONTRACT_BY_KEY)
    assert "GET /api/plan/engine-assumptions" in keys
    assert "POST /api/plan/engine-assumptions" in keys
    ok = validate_payload(
        "GET",
        "/api/plan/engine-assumptions",
        {"success": True, "path": "system_config.csv", "rows": []},
    )
    assert ok == []


def test_docs_mark_batch_assumption_editing_complete():
    api = read("documentation/DESIGN.md")
    changelog = read("documentation/reference/GOLDEN_MASTER_CHANGELOG.md")
    assert "`/api/plan/engine-assumptions`" in api
    assert "Roadmap continuation: batch assumption editing" in changelog
