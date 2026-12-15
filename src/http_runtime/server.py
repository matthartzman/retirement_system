from __future__ import annotations

"""Stdlib local HTTP server adapter for the retirement dashboard."""

import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import peer_trust
from .host_guard import assert_safe_to_bind, body_too_large
from .wsgi_facade import Response


class _Handler(BaseHTTPRequestHandler):
    server_version = "RetirementStdlibHTTP/1.0"

    def _handle(self) -> None:
        try:
            length = max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            length = -1
        if length < 0 or body_too_large(length):
            self.send_response(413 if length >= 0 else 400)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            return
        body = self.rfile.read(length) if length else b""
        headers = {k: v for k, v in self.headers.items()}
        app = getattr(self.server, "retirement_app")
        response: Response = app.handle_http(self.command, self.path, headers, body, self.client_address[0] if self.client_address else "127.0.0.1")
        self._send_response(response)

    def _send_response(self, response: Response) -> None:
        payload = response.get_data()
        self.send_response(int(response.status_code))
        sent_length = False
        for key, value in response.headers.items():
            if str(key).lower() == "content-length":
                sent_length = True
            self.send_header(str(key), str(value))
        if not sent_length:
            self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command.upper() != "HEAD":
            self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def do_HEAD(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def do_POST(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def do_PUT(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def do_PATCH(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def do_DELETE(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def do_OPTIONS(self) -> None:  # noqa: N802 - stdlib API
        self._handle()

    def log_message(self, fmt: str, *args: Any) -> None:  # pragma: no cover - console diagnostics only
        return


class LocalHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process (another account's worker, say) bind or co-bind a port
    # that is already serving, so the port is taken exclusively (SO_EXCLUSIVEADDRUSE in server_bind) and
    # address reuse is off. On POSIX SO_REUSEADDR only skips TIME_WAIT, so a restart still rebinds at once.
    allow_reuse_address = sys.platform != "win32"
    # The stdlib backlog is 5: a browser opening ~100 parallel connections (HTTP/2 through Funnel) then gets
    # connections refused on Windows. 256 is ample for a loopback listener.
    request_queue_size = 256

    # A listener behind Tailscale Funnel sets this to ``peer_trust.default_check()``: ``(client_address, server_address) -> bool``,
    # whether the connecting process may vouch for ``X-Forwarded-For`` (W2-12). None: every peer is believed, as before.
    forwarder_check: Any = None

    def __init__(self, server_address: tuple[str, int], app: Any) -> None:
        super().__init__(server_address, _Handler)
        self.retirement_app = app

    def process_request_thread(self, request, client_address) -> None:  # noqa: ANN001
        check = self.forwarder_check
        try:
            peer_trust.set_verdict(None if check is None else bool(check(client_address, self.server_address)))
            super().process_request_thread(request, client_address)
        finally:
            peer_trust.set_verdict(None)

    def server_bind(self) -> None:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        super().server_bind()


def _configured_token() -> str:
    from ..runtime_config import load_runtime_config  # noqa: PLC0415

    return str(load_runtime_config().server_api_token or "")


def run_local_server(app: Any, host: str = "127.0.0.1", port: int = 5050, debug: bool = False) -> None:  # noqa: ARG001
    assert_safe_to_bind(host, _configured_token())
    server = LocalHTTPServer((host, int(port)), app)
    print(f"Retirement stdlib HTTP runtime listening on http://{host}:{int(port)}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:  # pragma: no cover
        pass
    finally:
        server.server_close()
