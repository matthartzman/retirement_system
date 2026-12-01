"""The allocation optimizer preview's route (W4-04: the UI half of this file moved to
tests/frontend/allocation_preview_strategy_optimize.test.mjs, which runs the real table and request code)."""
from __future__ import annotations

import src.server  # noqa: F401 - registers every route module
from src.server.route_registry import declarations


def test_routes_expose_allocation_preview_endpoint():
    decl = declarations().get(("POST", "/api/allocation-preview"))
    assert decl is not None, "the preview the asset-class table asks for must be a POST route"
    assert decl.endpoint == "allocation_preview"
