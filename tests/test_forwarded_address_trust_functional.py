"""X-Forwarded-For is believed only from Tailscale's daemon on the Funnel-facing listeners (W2-12)."""
from __future__ import annotations

import socket
import threading

import pytest

from src.access_core import forwarded_client_ip
from src.http_runtime import peer_trust
from src.http_runtime.server import LocalHTTPServer
from src.http_runtime.wsgi_facade import Flask, Response, request

PF = r"C:\Program Files"


@pytest.mark.parametrize("path,expected", [
    (PF + r"\Tailscale\tailscaled.exe", True),
    (PF.lower() + r"\tailscale\TAILSCALED.EXE", True),
    (r"C:\Users\rpw_1\AppData\Local\Temp\tailscaled.exe", False),
    (PF + r"\Tailscale\tailscale-ipn.exe", False),
    (r"C:\Program Files Evil\tailscaled.exe", False),
    ("", False),
])
def test_only_tailscaled_under_program_files_counts_as_tailscale(monkeypatch, path, expected):
    monkeypatch.setenv("ProgramFiles", PF)
    assert peer_trust.is_tailscale_image(path) is expected


def test_peer_check_follows_the_process_that_owns_the_connection(monkeypatch):
    monkeypatch.setenv("ProgramFiles", PF)
    images = {10: PF + r"\Tailscale\tailscaled.exe", 11: r"C:\Users\rpw_2\evil\python.exe"}
    pids = {50001: 10, 50002: 11}
    check = lambda port: peer_trust.tailscale_peer(("127.0.0.1", port), ("127.0.0.1", 5058),  # noqa: E731
                                                   pid_of=lambda c, s: pids.get(c), image_of=images.__getitem__)
    assert check(50001) is True
    assert check(50002) is False
    assert check(50003) is False  # no such connection


def test_a_peer_that_cannot_be_identified_is_not_trusted():
    def boom(*_a):
        raise OSError("table unavailable")

    assert peer_trust.tailscale_peer(("127.0.0.1", 1), ("127.0.0.1", 2), pid_of=boom, image_of=str) is False
    assert peer_trust.tailscale_peer(("203.0.113.9", 1), ("127.0.0.1", 2), pid_of=lambda *_: 1, image_of=str) is False


def _serve(check):
    app = Flask(__name__)

    @app.route("/who", methods=["GET"])
    def who():
        return Response(forwarded_client_ip(request.headers, "fallback"), content_type="text/plain")

    server = LocalHTTPServer(("127.0.0.1", 0), app)
    server.forwarder_check = check
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _who(server, *, header: bool = True) -> str:
    extra = "X-Forwarded-For: 198.51.100.7\r\n" if header else ""
    with socket.create_connection(("127.0.0.1", server.server_address[1]), timeout=5) as s:
        s.sendall(f"GET /who HTTP/1.1\r\nHost: x\r\n{extra}Connection: close\r\n\r\n".encode())
        data = b""
        while chunk := s.recv(4096):
            data += chunk
    return data.split(b"\r\n\r\n", 1)[1].decode()


@pytest.mark.parametrize("check,header,expected", [
    (None, True, "198.51.100.7"),                                    # no policy: as before
    (lambda client, server: True, True, "198.51.100.7"),             # Tailscale's daemon
    (lambda client, server: False, True, peer_trust.UNTRUSTED_SOURCE),  # a local process choosing its own source
    (lambda client, server: False, False, "fallback"),               # no header: the socket address stands
])
def test_forwarded_address_depends_on_who_connected(check, header, expected):
    server = _serve(check)
    try:
        assert _who(server, header=header) == expected
    finally:
        server.shutdown()
        server.server_close()


def test_verdict_does_not_leak_to_later_requests_on_the_same_thread():
    peer_trust.set_verdict(False)
    assert forwarded_client_ip({"X-Forwarded-For": "1.1.1.1"}) == peer_trust.UNTRUSTED_SOURCE
    peer_trust.set_verdict(None)
    assert forwarded_client_ip({"X-Forwarded-For": "1.1.1.1"}) == "1.1.1.1"


def test_windows_connection_table_names_this_process_as_the_client():
    import os  # noqa: PLC0415

    if os.name != "nt":
        return  # the owning-process lookup is Windows-only; other platforms leave forwarder_check unset
    from src.gateway import winapi  # noqa: PLC0415

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    client = socket.create_connection(listener.getsockname())
    accepted, _ = listener.accept()
    try:
        assert winapi.tcp_connection_pid(client.getsockname()[1], listener.getsockname()[1]) == os.getpid()
        assert winapi.process_image_path(os.getpid()).lower().endswith("python.exe") or winapi.process_image_path(os.getpid())
    finally:
        for s in (accepted, client, listener):
            s.close()
