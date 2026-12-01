from pathlib import Path
import importlib.util


ROOT = Path(__file__).resolve().parents[1]


def _load_app_core_without_flask():
    import sys, types
    if 'flask' not in sys.modules:
        flask = types.ModuleType('flask')
        class Flask:
            def __init__(self, *a, **k): pass
            def route(self, *a, **k):
                def deco(f): return f
                return deco
            def errorhandler(self, *a, **k):
                def deco(f): return f
                return deco
            def before_request(self, f): return f
            def after_request(self, f): return f
        flask.Flask = Flask
        flask.g = types.SimpleNamespace()
        flask.jsonify = lambda *a, **k: {'args': a, 'kwargs': k}
        flask.make_response = lambda x=None, *a, **k: x
        flask.redirect = lambda *a, **k: None
        flask.request = types.SimpleNamespace(method='GET')
        flask.send_file = lambda *a, **k: None
        flask.send_from_directory = lambda *a, **k: None
        flask.url_for = lambda *a, **k: ''
        sys.modules['flask'] = flask
        exc = types.ModuleType('werkzeug.exceptions')
        class HTTPException(Exception):
            code = 500
            description = ''
        exc.HTTPException = HTTPException
        sys.modules['werkzeug.exceptions'] = exc
        prox = types.ModuleType('werkzeug.middleware.proxy_fix')
        class ProxyFix:
            def __init__(self, app, *a, **k): self.app = app
            def __call__(self, environ, start_response): return self.app(environ, start_response)
        prox.ProxyFix = ProxyFix
        sys.modules['werkzeug.middleware.proxy_fix'] = prox
    spec = importlib.util.spec_from_file_location('app_core_for_test', ROOT / 'src/server/app_core.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_canonical_large_discretionary_rows_are_visible_as_planned_spending(tmp_path):
    from tests.strategy_service_rows import service_over_rows
    mod = _load_app_core_without_flask()
    section = 'Cashflow'
    rows = [
        (section, 'Large Discretionary Expenses', 'extra_1_type', 'Weddings'),
        (section, 'Large Discretionary Expenses', 'extra_1_amount', '$100,000'),
        (section, 'Large Discretionary Expenses', 'extra_1_year', '2027'),
        (section, 'Large Discretionary Expenses', 'extra_2_type', 'Home Projects'),
        (section, 'Large Discretionary Expenses', 'extra_2_amount', '$25,000'),
        (section, 'Large Discretionary Expenses', 'extra_2_start_year', '2026'),
        (section, 'Large Discretionary Expenses', 'extra_2_end_year', '2030'),
    ]
    service, store, _events = service_over_rows(
        tmp_path, rows, normalize_large_discretionary_type=mod._normalize_large_discretionary_type)
    with store:
        payload, status = service.large_discretionary_payload()
    assert status == 200
    events = payload['events']
    assert [e['type'] for e in events] == ['Wedding', 'Other']
    assert events[0]['amount'] == '$100,000'
    assert events[1]['start_year'] == '2026'


def test_engine_reads_only_canonical_large_discretionary_section():
    src = (ROOT / 'src/data_io.py').read_text(encoding='utf-8') + (ROOT / 'src/parsing/client_sections.py').read_text(encoding='utf-8')
    assert "Large Discretionary Expenses" in src
    assert "Travel & Extras" not in src
