"""The routes behind four UI journeys are declared with the method the UI uses.

The UI half of each journey (which request each step sends, and what it does with the answer) is run
against the real functions in tests/frontend/workflow_journey_wiring.test.mjs. Executed end-to-end
coverage is in test_e2e_build_journey.py and test_workflow_route_plumbing_contract.py.
"""
import pytest

from src.server import app  # noqa: F401  -- importing the app registers every route module
from src.server.route_registry import declaration

JOURNEY_ROUTES = [
    # first run to build
    ("GET", "/api/build/preflight"),
    ("POST", "/api/build/start"),
    # transactions to spending
    ("PUT", "/api/ytd/transactions/bulk"),
    ("GET", "/api/spending/model"),
    # holdings to allocation
    ("POST", "/api/holdings"),
    ("POST", "/api/allocation-preview"),
    # save as, load and snapshot
    ("POST", "/api/plan/save-as"),
    ("POST", "/api/plan/load-file"),
    ("POST", "/api/plan/exit-snapshot"),
]


@pytest.mark.parametrize(("method", "rule"), JOURNEY_ROUTES)
def test_journey_route_is_declared(method, rule):
    assert declaration(method, rule) is not None, f"{method} {rule} is not a declared route"
