"""Financial Insight's internet-facing listener (5058) runs on the gateway's hardened server (W2-11):
slow or oversized pre-auth requests are cut off while the owner's 5057 listener keeps answering."""
from __future__ import annotations

import socket
import threading
import time

import pytest

from financial_trends_reporter.listeners import GUEST_BODY_LIMIT, PRE_AUTH_BODY_LIMIT, ListenerApp
from src.http_runtime.hardened_server import HardenedHTTPServer
from src.http_runtime.server import LocalHTTPServer
from src.http_runtime.wsgi_facade import Flask, Response


def _app():
    app = Flask(__name__)
    seen = []

    @app.route("/ping", methods=["GET", "POST"])
    def ping():
        from src.http_runtime.wsgi_facade import request  # noqa: PLC0415
        seen.append(len(request.get_data()))
        return Response("pong", content_type="text/plain")

    app.guest_session_check = lambda headers: "good-session" in str(headers.get("Cookie", ""))
    app.seen = seen
    return app


def _serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _raw(port, payload: bytes, *, read=True, timeout=5.0) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        s.sendall(payload)
        if not read:
            return b""
        s.settimeout(timeout)
        out = b""
        try:
            while chunk := s.recv(4096):
                out += chunk
        except (TimeoutError, OSError):
            pass
        return out


@pytest.fixture()
def remote():
    app = _app()
    srv = _serve(HardenedHTTPServer(("127.0.0.1", 0), ListenerApp(app, "remote"), max_connections=2, request_deadline=1.0))
    yield app, srv
    srv.shutdown()
    srv.server_close()


def _status_of(send, status: bytes, tries: int = 5) -> bool:
    """True when ``send()`` shows ``status``. A server that refuses without reading the body can reset the connection
    before the client reads the reply (a race, mostly on Windows), so the exchange is repeated a few times."""
    for _ in range(tries):
        if status in send()[:20]:
            return True
        time.sleep(0.1)
    return False


def _post(port, body: bytes, cookie: str = "") -> bytes:
    head = f"POST /ping HTTP/1.1\r\nHost: x\r\nContent-Length: {len(body)}\r\nConnection: close\r\n"
    if cookie:
        head += f"Cookie: {cookie}\r\n"
    return _raw(port, head.encode() + b"\r\n" + body)


def test_pre_auth_body_over_the_cap_is_refused_before_it_is_read(remote):
    app, srv = remote
    port = srv.server_address[1]
    assert _status_of(lambda: _post(port, b"x" * (PRE_AUTH_BODY_LIMIT + 1)), b" 413 ")
    assert app.seen == []
    assert b" 200 " in _post(port, b"x" * 100)[:20]


def test_a_signed_in_guest_gets_the_larger_but_still_small_cap(remote):
    app, srv = remote
    port = srv.server_address[1]
    assert b" 200 " in _post(port, b"x" * (PRE_AUTH_BODY_LIMIT + 10), cookie="trends_session=good-session")[:20]
    assert _status_of(lambda: _post(port, b"x" * (GUEST_BODY_LIMIT + 1), cookie="trends_session=good-session"), b" 413 ")


def test_a_request_that_dribbles_its_body_is_closed_at_the_deadline(remote):
    _, srv = remote
    port = srv.server_address[1]
    start = time.monotonic()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(b"POST /ping HTTP/1.1\r\nHost: x\r\nContent-Length: 50\r\n\r\n")
        for _ in range(10):
            time.sleep(0.3)
            try:
                s.sendall(b"a")
            except OSError:
                break
        s.settimeout(3)
        try:
            s.recv(1024)
        except (TimeoutError, OSError):
            pass
    assert time.monotonic() - start < 4.5


def test_connections_over_the_semaphore_are_refused_and_the_owner_listener_stays_responsive():
    owner_app = _app()
    owner = _serve(LocalHTTPServer(("127.0.0.1", 0), ListenerApp(owner_app, "local")))
    srv = _serve(HardenedHTTPServer(("127.0.0.1", 0), ListenerApp(_app(), "remote"), max_connections=2, request_deadline=3.0))
    port = srv.server_address[1]
    holders = []
    try:
        for _ in range(2):  # two connections that send nothing hold both slots
            holders.append(socket.create_connection(("127.0.0.1", port), timeout=5))
        time.sleep(0.3)
        assert _status_of(lambda: _raw(port, b"GET /ping HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"), b" 503 ")
        answered = _raw(owner.server_address[1], b"GET /ping HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        assert b" 200 " in answered[:20] or b" 403 " in answered[:20] or b" 401 " in answered[:20]
    finally:
        for h in holders:
            h.close()
        for s in (srv, owner):
            s.shutdown()
            s.server_close()
