from __future__ import annotations

from src.market_data import MarketDataProvider


def test_verbose_symbol_tester_records_command_response_and_selected_price(monkeypatch, tmp_path):
    provider = MarketDataProvider(cache_path=tmp_path / "cache.json", diagnostics_path=tmp_path / "diag.json")
    provider.configure_holdings_pricing(mode="LIVE", cache_hours=24)
    provider.fmp_api_key = "test-fmp-key"
    provider.alpha_vantage_api_key = "test-alpha-key"

    def fake_probe_json(provider_name, symbol, url):
        attempt = {
            "transport": "mock",
            "command": {"method": "GET", "url": url.replace("test-fmp-key", "***").replace("test-alpha-key", "***")},
            "ok": True,
            "status_code": 200,
            "elapsed_ms": 3,
            "response_preview": "mock response",
        }
        if "Yahoo Finance chart-query1" in provider_name:
            return {"chart": {"result": [{"meta": {"regularMarketPrice": 123.45}}]}}, None, [attempt]
        return {}, None, [attempt]

    def fake_probe_text(provider_name, symbol, url, accept="text/csv,*/*"):
        return "Symbol,Date,Time,Open,High,Low,Close,Volume\nVTI,2026-06-14,22:00,1,1,1,88.00,100\n", None, [{"transport": "mock", "command": {"method": "GET", "url": url}, "ok": True, "status_code": 200, "elapsed_ms": 2, "response_preview": "csv"}]

    monkeypatch.setattr(provider, "_probe_http_json", fake_probe_json)
    monkeypatch.setattr(provider, "_probe_http_text", fake_probe_text)
    trace = provider.verbose_symbol_test("vti")
    assert trace["success"] is True
    assert trace["symbol"] == "VTI"
    assert trace["selected_provider"] == "yahoo"
    assert trace["selected_price"] == 123.45
    assert trace["steps"]
    assert any(step["attempts"][0]["command"]["method"] == "GET" for step in trace["steps"] if step.get("attempts"))
    assert any(step.get("provider") == "stooq" and step.get("parsed_price") == 88.0 for step in trace["steps"])


def test_verbose_symbol_tester_skips_keyed_providers_when_keys_missing(monkeypatch, tmp_path):
    provider = MarketDataProvider(cache_path=tmp_path / "cache.json", diagnostics_path=tmp_path / "diag.json")
    provider.fmp_api_key = None
    provider.alpha_vantage_api_key = None
    monkeypatch.setattr(provider, "refresh_api_keys", lambda: None)
    monkeypatch.setattr(provider, "_probe_http_json", lambda provider_name, symbol, url: ({}, "mock failure", []))
    monkeypatch.setattr(provider, "_probe_http_text", lambda provider_name, symbol, url, accept="text/csv,*/*": ("", "mock failure", []))
    trace = provider.verbose_symbol_test("VTI")
    skipped = [s for s in trace["steps"] if s.get("outcome") == "skipped"]
    assert any(s.get("provider") == "financial_modeling_prep" for s in skipped)
    assert any(s.get("provider") == "alpha_vantage" for s in skipped)


def test_single_symbol_tester_route_is_declared_and_returns_the_provider_trace(monkeypatch):
    """The POST route exists, and its service runs MarketDataProvider.verbose_symbol_test and reports
    live_pricing_working from the trace (the admin and planner testers both read that flag)."""
    import src.server  # noqa: F401 - registers the routes
    from src.server import route_registry
    from src.server_services import pricing_service

    for method, rule in (("POST", "/api/prices/test-symbol"), ("POST", "/api/prices/test-symbol/start"),
                         ("GET", "/api/prices/test-symbol/status/<job_id>")):
        assert route_registry.declaration(method, rule) is not None, rule
    seen = []

    class FakeProvider:
        def verbose_symbol_test(self, symbol, on_step=None):
            seen.append(symbol)
            return {"success": True, "symbol": symbol, "selected_provider": "yahoo", "steps": []}

    monkeypatch.setattr(pricing_service, "configured_market_data_provider", lambda: (FakeProvider(), {"backend": "test"}))
    audits = []
    payload, status = pricing_service.single_symbol_test_payload({"symbol": " vti "}, workspace_id="w",
                                                                 audit=lambda *a: audits.append(a))
    assert status == 200 and seen == ["VTI"]
    assert payload["live_pricing_working"] is True and payload["result"]["selected_provider"] == "yahoo"
    assert audits and audits[0][0] == "price_symbol_tested"
    assert pricing_service.single_symbol_test_payload({"symbol": ""}, workspace_id="w")[1] == 400


# The admin and planner tester panels (rendering, request, trace, messages) are exercised by behaviour in
# tests/frontend/pricing_symbol_tester.test.mjs.
