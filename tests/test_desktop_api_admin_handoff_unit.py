"""W2-03: the planner's hand-off to the Admin app says so in the app when the Admin app is not running."""
from __future__ import annotations

from src import desktop_api
from src.http_runtime import local_token_gate


def test_a_stopped_admin_app_gives_a_message_and_opens_nothing(monkeypatch):
    monkeypatch.setattr(local_token_gate, "request_open_url", lambda *a, **k: None)
    opened = []
    out = desktop_api.open_admin_app(opened.append)
    assert out == {"success": False, "error": desktop_api.ADMIN_NOT_RUNNING} and opened == []
    assert "Admin" in out["error"] and "not running" in out["error"]


def test_a_running_admin_app_opens_the_one_time_link(monkeypatch):
    monkeypatch.setattr(local_token_gate, "request_open_url", lambda base, root, name: f"{base}open?n=abc&app={name}")
    opened = []
    assert desktop_api.open_admin_app(opened.append) == {"success": True}
    assert opened == ["http://127.0.0.1:5056/open?n=abc&app=admin"]
