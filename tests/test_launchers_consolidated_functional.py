"""Every launcher lives in the root ``launchers/`` folder, and one master script recreates every shortcut."""
import runpy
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
                 "Retirement Planner - Remote Admin"):
        assert any(f"{name}.lnk" in s for s in scripts), name
    restart = next(s for s in scripts if "Restart Server.lnk" in s)
    assert "start_trends_server.ps1" in restart and "-Restart" in restart
    assert "open_remote.ps1" in next(s for s in scripts if "Remote Admin.lnk" in s)
    assert "-Role admin" in next(s for s in scripts if "Remote Admin.lnk" in s)
