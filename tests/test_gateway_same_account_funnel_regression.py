"""W2-15 (R1214-SEC-05): the gateway refuses to serve the internet with every member's worker under its own account.

--funnel-port with --data-root needs --launcher per-account, or the explicit --allow-same-account-on-funnel override,
which is logged as an error.
"""

from __future__ import annotations

import logging
import threading

from src.gateway.server import _parser, check_launcher_args, run_gateway


def _args(*extra):
    return _parser().parse_args(["--db", "g.db", "--public-origin", "https://node.example.ts.net:8443", *extra])


def test_funnel_with_workers_and_the_default_launcher_is_refused():
    reason = check_launcher_args(_args("--funnel-port", "0", "--data-root", "d"))
    assert reason and "--launcher per-account" in reason and "--allow-same-account-on-funnel" in reason


def test_per_account_override_local_only_or_no_workers_are_allowed():
    assert check_launcher_args(_args("--funnel-port", "0", "--data-root", "d", "--launcher", "per-account")) is None
    assert check_launcher_args(_args("--funnel-port", "0", "--data-root", "d", "--allow-same-account-on-funnel")) is None
    assert check_launcher_args(_args("--local-port", "0", "--data-root", "d")) is None
    assert check_launcher_args(_args("--funnel-port", "0")) is None


def test_run_gateway_refuses_before_it_opens_anything(tmp_path, capsys):
    stop = threading.Event()
    argv = ["--db", str(tmp_path / "g.db"), "--funnel-port", "0", "--public-origin", "https://node.example.ts.net:8443",
            "--no-tailscale-check", "--data-root", str(tmp_path / "data")]
    assert run_gateway(argv, stop) == 2
    assert "--launcher per-account" in capsys.readouterr().err
    assert not (tmp_path / "g.db").exists()


def test_the_override_starts_and_logs_an_error(tmp_path, caplog):
    stop = threading.Event()
    stop.set()  # past the checks, the gateway stops at once
    argv = ["--db", str(tmp_path / "g.db"), "--funnel-port", "0", "--public-origin", "https://node.example.ts.net:8443",
            "--no-tailscale-check", "--data-root", str(tmp_path / "data"), "--allow-same-account-on-funnel"]
    with caplog.at_level(logging.ERROR, logger="retirement.gateway.server"):
        assert run_gateway(argv, stop) == 0
    assert any("not isolated by the OS" in r.getMessage() for r in caplog.records if r.levelno == logging.ERROR)
