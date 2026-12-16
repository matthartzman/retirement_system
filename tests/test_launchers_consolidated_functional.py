"""Every launcher lives in the root ``launchers/`` folder, and one master script recreates every shortcut."""
import os
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAUNCHERS = ROOT / "launchers"
INSTALLER = ROOT / "tools" / "INSTALL_DESKTOP_ICON.py"
MOVED = ["START_TRENDS_APP.bat", "START_TRENDS_APP.ps1", "START_ADMIN_APP.bat", "reporter_startup_task.ps1",
         "register_trends_server_task.ps1", "register_trends_report_task.ps1", "start_trends_server.ps1",
         "stop_trends_server.ps1"]
NEW = ["RESTART_INSIGHTS.bat", "open_remote.ps1", "OPEN_REMOTE_USER.bat", "OPEN_REMOTE_ADMIN.bat",
       "CREATE_ALL_SHORTCUTS.bat"]


@pytest.mark.parametrize("name", MOVED + NEW)
def test_launcher_is_in_the_root_launchers_folder(name):
    assert (LAUNCHERS / name).is_file()


def test_no_launcher_folders_left_beside_the_apps():
    assert not (ROOT / "financial_trends_reporter" / "launchers").exists()
    assert not (ROOT / "financial_trends_reporter" / "tools" / "launchers").exists()
    assert not (ROOT / "admin_app" / "launchers").exists()


def test_scripts_resolve_the_repo_root_one_level_up():
    for name in ("START_TRENDS_APP.bat", "START_ADMIN_APP.bat", "RESTART_INSIGHTS.bat"):
        assert 'cd /d "%~dp0.."' in (LAUNCHERS / name).read_text(encoding="utf-8")
    for name in ("start_trends_server.ps1", "register_trends_server_task.ps1", "register_trends_report_task.ps1"):
        text = (LAUNCHERS / name).read_text(encoding="utf-8")
        assert 'Join-Path $PSScriptRoot "..")' in text and '"financial_trends_reporter"' in text


def test_remote_admin_and_user_open_the_gateway_pages():
    text = (LAUNCHERS / "open_remote.ps1").read_text(encoding="utf-8")
    assert '"/gateway/admin"' in text and '"/login"' in text and "^https://" in text
    assert "-Role admin" in (LAUNCHERS / "OPEN_REMOTE_ADMIN.bat").read_text(encoding="utf-8")
    assert "-Role user" in (LAUNCHERS / "OPEN_REMOTE_USER.bat").read_text(encoding="utf-8")


def test_master_script_runs_the_installer():
    assert "tools\\INSTALL_DESKTOP_ICON.py" in (LAUNCHERS / "CREATE_ALL_SHORTCUTS.bat").read_text(encoding="utf-8")


def test_installer_makes_every_shortcut(tmp_path, monkeypatch):
    calls: list[list[str]] = []
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr("platform.system", lambda: "Windows")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(list(cmd)) or subprocess.CompletedProcess(cmd, 0))
    runpy.run_path(str(INSTALLER))
    scripts = [c[-1] for c in calls if c and c[0] == "powershell" and c[-2] == "-Command"]
    for name in ("Retirement Planner", "Retirement Planner - Reset Local Mode", "Financial Insight",
                 "Retirement Planner Admin", "Update Retirement Server", "Financial Insight - Restart Server",
                 "Financial Insight - Stop Server", "Retirement Planner - Remote User",
                 "Retirement Planner - Remote Admin", "Retirement Planner - Change Server Address"):
        assert any(f"{name}.lnk" in s for s in scripts), name
    restart = next(s for s in scripts if "Restart Server.lnk" in s)
    assert "start_trends_server.ps1" in restart and "-Restart" in restart
    assert "open_remote.ps1" in next(s for s in scripts if "Remote Admin.lnk" in s)
    assert "-Role admin" in next(s for s in scripts if "Remote Admin.lnk" in s)
    assert "-Reset" in next(s for s in scripts if "Change Server Address.lnk" in s)


def _run_open_remote(tmp_path, stubs, args=""):
    """Run a copy of the script laid out as <parent>/Retirement Planner beside <parent>/Server,
    with the browser (and anything in ``stubs``) replaced by PowerShell functions."""
    launchers = tmp_path / "Retirement Planner" / "launchers"
    launchers.mkdir(parents=True)
    script = Path(shutil.copy(LAUNCHERS / "open_remote.ps1", launchers))
    env = {k: v for k, v in os.environ.items() if k != "RETIREMENT_REMOTE_ORIGIN"}
    command = f"function Start-Process {{ }}; {stubs}; & '{script}' -Role admin {args}"
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command],
                          capture_output=True, text=True, timeout=60, env=env)


_needs_powershell = pytest.mark.skipif(not shutil.which("powershell"), reason="Windows PowerShell only")


@_needs_powershell
def test_remote_opener_reads_the_server_installed_beside_the_checkout(tmp_path):
    state = tmp_path / "Server" / "state"
    state.mkdir(parents=True)
    (state / "gateway.json").write_text('{"argv": ["--public-origin", "https://server.example:8443"]}', encoding="utf-8")
    done = _run_open_remote(tmp_path, "$null = 0")
    assert "Opening https://server.example:8443/gateway/admin" in done.stdout, done.stderr


@_needs_powershell
def test_remote_opener_asks_when_the_server_folder_is_locked(tmp_path):
    """The server's state folder is closed to ordinary accounts, where Test-Path throws; the
    script died there and its window vanished before anyone could read why."""
    stubs = ("function Test-Path { param($Path) if ($Path -like '*gateway.json') { throw 'Access is denied' }; "
             r"Microsoft.PowerShell.Management\Test-Path $Path }; "
             "function Read-Host { 'https://typed.example:8443' }")
    done = _run_open_remote(tmp_path, stubs)
    assert "Opening https://typed.example:8443/gateway/admin" in done.stdout, done.stderr


def _save_origin(tmp_path, text):
    saved = tmp_path / "Retirement Planner" / "local_state" / "remote_origin.txt"
    saved.parent.mkdir(parents=True)
    saved.write_text(text + "\n", encoding="ascii")
    return saved


@_needs_powershell
def test_remote_opener_reset_asks_again_and_replaces_a_wrong_saved_address(tmp_path):
    """W2-09: a mistyped saved address can be re-entered from the shortcut."""
    saved = _save_origin(tmp_path, "https://typo.example:8443")
    done = _run_open_remote(tmp_path, "function Read-Host { 'https://right.example:8443' }", "-Reset")
    assert "Opening https://right.example:8443/gateway/admin" in done.stdout, done.stderr
    assert saved.read_text(encoding="ascii").strip() == "https://right.example:8443"


@_needs_powershell
def test_remote_opener_names_the_saved_file_and_the_reset_when_it_uses_it(tmp_path):
    _save_origin(tmp_path, "https://saved.example:8443")
    done = _run_open_remote(tmp_path, "$null = 0")
    assert "Opening https://saved.example:8443/gateway/admin" in done.stdout, done.stderr
    assert "remote_origin.txt" in done.stdout and "-Reset" in done.stdout


@_needs_powershell
def test_remote_opener_error_for_a_bad_saved_address_names_the_file_and_the_reset(tmp_path):
    _save_origin(tmp_path, "http://not-https.example")
    done = _run_open_remote(tmp_path, "$null = 0")
    assert done.returncode != 0
    assert "remote_origin.txt" in done.stderr + done.stdout and "-Reset" in done.stderr + done.stdout


def test_remote_opener_has_a_reset_switch():
    text = (LAUNCHERS / "open_remote.ps1").read_text(encoding="utf-8")
    assert "[switch]$Reset" in text and "-not $Reset" in text
