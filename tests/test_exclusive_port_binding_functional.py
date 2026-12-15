"""Loopback listeners take their port exclusively, a launcher challenges the occupant before handing over the token,
and a busy remote port stops Financial Insight instead of being skipped."""
from __future__ import annotations

import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import financial_trends_reporter.main as insights_main
from src import active_plan
from src.http_runtime import local_token_gate as gate_mod
from src.http_runtime.server import LocalHTTPServer


def test_local_server_binds_exclusively_on_windows_and_never_reuses_there():
    if sys.platform == "win32":
        assert LocalHTTPServer.allow_reuse_address is False
        assert hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    seen = []

    class Spy(LocalHTTPServer):
        def server_bind(self):
            self.socket = _Wrap(self.socket, seen)
            super().server_bind()

    class _Wrap:
        def __init__(self, sock, log):
            self._s, self._log = sock, log

        def setsockopt(self, level, opt, value, *a):
            self._log.append((opt, value))
            return self._s.setsockopt(level, opt, value, *a)

        def __getattr__(self, name):
            return getattr(self._s, name)

    server = Spy(("127.0.0.1", 0), object())
    try:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            assert (exclusive, 1) in seen
    finally:
        server.server_close()


def test_second_bind_to_a_held_port_is_refused():
    first = LocalHTTPServer(("127.0.0.1", 0), object())
    try:
        port = first.server_address[1]
        with pytest.raises(OSError):
            LocalHTTPServer(("127.0.0.1", port), object())
    finally:
        first.server_close()


class _Impostor(BaseHTTPRequestHandler):
    seen_tokens: list[str] = []

    def do_POST(self):  # noqa: N802
        self.seen_tokens.append(self.headers.get(gate_mod.TOKEN_HEADER, ""))
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        body = json.dumps({"success": True, "proof": "0" * 64, "nonce": "stolen"}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):  # noqa: D401
        return


def test_launcher_never_sends_the_token_to_a_listener_that_cannot_prove_it_holds_it(tmp_path):
    gate_mod.write_private_file(gate_mod.token_file_path(tmp_path, "admin"), "real-token\n")
    _Impostor.seen_tokens.clear()
    server = HTTPServer(("127.0.0.1", 0), _Impostor)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        assert gate_mod.request_open_url(base, tmp_path, "admin") is None
        assert not any(_Impostor.seen_tokens)  # the nonce request, which carries the token, was never made
    finally:
        server.shutdown()
        server.server_close()


def test_challenge_proof_is_bound_to_the_token_and_the_challenge():
    gate = gate_mod.LocalTokenGate("admin", token="abc")
    assert gate.prove("x") == gate.prove("x")
    assert gate.prove("x") != gate.prove("y")
    assert gate.prove("x") != gate_mod.LocalTokenGate("admin", token="abd").prove("x")


def test_busy_remote_port_is_a_startup_error(monkeypatch, tmp_path, capsys):
    closed = []

    class FakeServer:
        def __init__(self, address, app):
            if address[1] == 5998:
                raise OSError("address in use")

        def server_close(self):
            closed.append(True)

    monkeypatch.setattr(insights_main, "LocalHTTPServer", FakeServer)
    monkeypatch.setattr(insights_main, "HardenedHTTPServer", FakeServer)
    monkeypatch.setattr(insights_main, "check_funnel_target", lambda port: None)
    monkeypatch.setattr(insights_main, "_port_in_use", lambda host, port: False)
    monkeypatch.setattr(insights_main, "sync_from_app", lambda *a, **k: None)
    monkeypatch.setattr(active_plan, "_NEVER_DEMO", active_plan._NEVER_DEMO)
    (tmp_path / "input").mkdir()
    code = insights_main.main(["--retirement-system-dir", str(tmp_path), "--no-open", "--port", "5999", "--remote-port", "5998"])
    assert code == 1
    assert closed == [True]
    assert "5998" in capsys.readouterr().err
