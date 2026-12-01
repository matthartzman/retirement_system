"""Page recommendations: the engine contract is documented.

What the recommendations do (one engine per page, suggestions only, source links, never applied) is
run against the real frontend functions in tests/frontend/page_recommendations.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "documentation" / "reference" / "GOLDEN_MASTER_CHANGELOG.md"


def test_recommendation_engine_is_documented():
    assert "# v11 page-local recommendation engine" in CHANGELOG.read_text(encoding="utf-8")
