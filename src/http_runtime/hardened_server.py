"""Hardened stdlib HTTP server shared by the gateway and Financial Insight's internet-facing listener (W2-11).

Per-read and total request deadlines, a connection cap answered with a 503 on the accept thread, a header-only
preflight before any body is read, and a body limit set per request by the app. The app given to the server must
offer ``preflight(method, target, headers, remote_addr) -> (refusal | None, body_limit)`` and ``handle_http``.
"""
from __future__ import annotations

import io
import logging
import socket
import threading
import time
from http.server import ThreadingHTTPServer

from .server import LocalHTTPServer, _Handler

LOG = logging.getLogger("retirement.gateway.server")

CLIENT_SOCKET_TIMEOUT = 60.0
# P7-O3 defaults. 256 connections: a Funnel (HTTP/2) page load can open ~130 at once and ten users at six each is 60; a proxied request
# holds its thread while the worker answers. 30 s is a generous total for a request line, headers and a body.
DEFAULT_MAX_CONNECTIONS = 256
DEFAULT_REQUEST_DEADLINE = 30.0
_BUSY = (b"HTTP/1.0 503 Service Unavailable\r\nRetry-After: 5\r\nContent-Type: text/plain\r\nContent-Length: 38\r\n"
         b"Connection: close\r\n\r\nThe server is busy. Try again shortly.\n")


class DeadlineReader(io.RawIOBase):
    """Reads the socket under one overall deadline: each read may wait only for what is left of it, so a sender
    who dribbles a byte at a time cannot keep resetting a per-read timeout."""

    def __init__(self, sock: socket.socket, deadline_seconds: float, per_read: float) -> None:
        self._sock, self._per_read = sock, per_read
        self._deadline = time.monotonic() + deadline_seconds

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:  # noqa: ANN001
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the request was not received in time")
        self._sock.settimeout(min(left, self._per_read))
        return self._sock.recv_into(buffer)

    def done(self) -> None:
        """The request is fully read: later socket operations (the reply) use the ordinary timeout again."""
        self._sock.settimeout(self._per_read)


class HardenedHandler(_Handler):
    """Gate on the headers first, read a bounded body under a total deadline, then handle the request."""

    timeout = CLIENT_SOCKET_TIMEOUT

    def setup(self) -> None:
        super().setup()
        self._reader = DeadlineReader(self.connection, getattr(self.server, "request_deadline", DEFAULT_REQUEST_DEADLINE),
                                       self.timeout)
        self.rfile = io.BufferedReader(self._reader)

    def _refuse(self, status: int, message: str) -> None:
        self._reader.done()
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        LOG.info("refused %s %s: %s", self.command, status, message)
        self.close_connection = True

    def _handle(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            return self._refuse(400, "bad Content-Length")
        app = self.server.retirement_app
        headers = {k: v for k, v in self.headers.items()}
        remote = self.client_address[0] if self.client_address else "127.0.0.1"
        refusal, limit = app.preflight(self.command, self.path, headers, remote)
        if refusal is not None:  # refused on the headers alone; the body is never read
            self._reader.done()
            self.close_connection = True
            refusal.headers["Connection"] = "close"
            return self._send_response(refusal)
        if length > limit:
            return self._refuse(413, "body over the limit")
        try:
            body = self.rfile.read(length) if length else b""
        except (TimeoutError, OSError):
            self.close_connection = True
            return None
        self._reader.done()
        self._send_response(app.handle_http(self.command, self.path, headers, body, remote))


class HardenedHTTPServer(LocalHTTPServer):
    """No address reuse: on Windows SO_REUSEADDR lets a second process bind the same port. At most
    ``max_connections`` connections are served at once; the next one is refused with a 503 on the accept thread."""

    allow_reuse_address = False

    def __init__(self, server_address: tuple[str, int], app, *, max_connections: int = DEFAULT_MAX_CONNECTIONS,  # noqa: ANN001
                 request_deadline: float = DEFAULT_REQUEST_DEADLINE) -> None:
        ThreadingHTTPServer.__init__(self, server_address, HardenedHandler)
        self.retirement_app = app
        self.request_deadline = float(request_deadline)
        self._slots = threading.BoundedSemaphore(max(1, int(max_connections)))

    def process_request(self, request, client_address) -> None:  # noqa: ANN001
        if not self._slots.acquire(blocking=False):
            try:
                request.settimeout(1.0)
                request.sendall(_BUSY)
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:  # noqa: ANN001
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
