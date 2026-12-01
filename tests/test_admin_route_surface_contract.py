"""The admin route surface (was the route half of tests/test_admin_all_compact_functional.py, a source-text test; W4-04).

The raw CSV and reference-file editors retired (WP9.4: reference data lives in reference.db); the read-only
diagnostics stay. Asserted against the generated route manifest and the live route registry, not source text.
"""
from __future__ import annotations

import src.server  # noqa: F401 - registers every route module
from src.server import route_manifest
from src.server.route_registry import declarations


def _paths() -> set[str]:
    return {path for paths in route_manifest.ROUTE_MODULES.values() for path in paths}


def test_no_raw_file_editor_routes():
    paths = _paths()
    for retired in ("/api/admin/csv-file", "/api/admin/reference-files", "/api/admin/removed-client-registry"):
        assert retired not in paths, retired


def test_read_only_diagnostics_stay_and_are_get_only():
    assert {"/api/admin/diagnostics", "/api/workspace/diagnostics"} <= _paths()
    methods = {verb for verb, rule in declarations() if rule == "/api/admin/diagnostics"}
    assert methods == {"GET"}
