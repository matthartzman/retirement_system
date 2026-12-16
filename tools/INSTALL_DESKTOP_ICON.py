#!/usr/bin/env python3
"""Install desktop launchers for Retirement System v15."""
from __future__ import annotations
import platform, stat, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = Path.home() / 'Desktop'
DESKTOP.mkdir(exist_ok=True)
PY = 'pythonw' if platform.system() == 'Windows' else 'python3'
ICON = ROOT / 'frontend' / 'assets' / 'retirement_planner.ico'
UI_SCRIPT = ROOT / 'tools' / 'launchers' / 'START_DESKTOP.py'
RESET_SCRIPT = ROOT / 'tools' / 'set_local_mode.py'
TRENDS_SCRIPT = ROOT / 'financial_trends_reporter' / 'main.py'
ADMIN_SCRIPT = ROOT / 'admin_app' / 'main.py'

def write_bat(name: str, script: Path) -> Path:
    target = DESKTOP / f'{name}.bat'
    target.write_text(f'@echo off\ncd /d "{ROOT}"\n{PY} "{script}"\n', encoding='utf-8')
    return target

def psq(value: Path | str) -> str:
    return str(value).replace("'", "''")

def create_windows_shortcut(name: str, script: Path) -> Path | None:
    lnk = DESKTOP / f'{name}.lnk'
    ps = "\n".join([
        "$WshShell = New-Object -ComObject WScript.Shell",
        f"$Shortcut = $WshShell.CreateShortcut('{psq(lnk)}')",
        f"$Shortcut.TargetPath = '{PY}'",
        f"$Shortcut.Arguments = '\"{psq(script)}\"'",
        f"$Shortcut.WorkingDirectory = '{psq(ROOT)}'",
        "$Shortcut.WindowStyle = 1",
        f"$Shortcut.IconLocation = '{psq(ICON)}'",
        "$Shortcut.Save()",
    ])
    try:
        subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-Command',ps], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return lnk
    except Exception:
        return None

UPDATE_SCRIPT = ROOT / 'tools' / 'update_server.ps1'
UPDATE_NAME = 'Update Retirement Server'

def create_powershell_shortcut(name: str, script: Path, extra: str = '', keep_open: bool = False) -> Path | None:
    """A Windows shortcut that runs a PowerShell script (the update script elevates itself).

    ``extra`` is appended to the script's arguments. ``keep_open`` holds the window a few seconds so a
    one-line result can be read."""
    lnk = DESKTOP / f'{name}.lnk'
    if keep_open:
        args = f'-NoProfile -ExecutionPolicy Bypass -Command "& \'{script}\' {extra}; Start-Sleep -Seconds 3"'
    else:
        args = f'-NoProfile -ExecutionPolicy Bypass -File "{script}"' + (f' {extra}' if extra else '')
    ps = "\n".join([
        "$WshShell = New-Object -ComObject WScript.Shell",
        f"$Shortcut = $WshShell.CreateShortcut('{psq(lnk)}')",
        "$Shortcut.TargetPath = 'powershell.exe'",
        f"$Shortcut.Arguments = '{psq(args)}'",
        f"$Shortcut.WorkingDirectory = '{psq(ROOT)}'",
        "$Shortcut.WindowStyle = 1",
        f"$Shortcut.IconLocation = '{psq(ICON)}'",
        "$Shortcut.Save()",
    ])
    try:
        subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-Command',ps], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return lnk
    except Exception:
        return None

LAUNCHERS_DIR = ROOT / 'launchers'
# (shortcut name, script, extra arguments, keep the window open a few seconds). Scripts live in launchers/.
POWERSHELL_SHORTCUTS = [
    ('Financial Insight - Restart Server', LAUNCHERS_DIR / 'start_trends_server.ps1', '-Restart', True),
    ('Financial Insight - Stop Server', LAUNCHERS_DIR / 'stop_trends_server.ps1', '', True),
    ('Retirement Planner - Remote User', LAUNCHERS_DIR / 'open_remote.ps1', '-Role user', False),
    ('Retirement Planner - Remote Admin', LAUNCHERS_DIR / 'open_remote.ps1', '-Role admin', False),
    # W2-09: re-enter a wrong saved server address (the prompt needs the window open).
    ('Retirement Planner - Change Server Address', LAUNCHERS_DIR / 'open_remote.ps1', '-Role user -Reset', True),
]

launchers = [
    ('Retirement Planner', UI_SCRIPT, 'Start Retirement System'),
    ('Retirement Planner - Reset Local Mode', RESET_SCRIPT, 'Reset Retirement System to local mode'),
    ('Financial Insight', TRENDS_SCRIPT, 'Start Financial Insight'),
    # Separate loopback-only app (port 5056). The planner's launcher never starts it; only this shortcut does.
    ('Retirement Planner Admin', ADMIN_SCRIPT, 'Start the Retirement System Admin app'),
]
# Launchers renamed since an earlier install; their old shortcuts would sit beside the new ones.
RETIRED = ['Financial Trends Reporter']
for old in RETIRED:
    for ext in ('.lnk', '.bat', '.command', '.desktop'):
        (DESKTOP / f'{old}{ext}').unlink(missing_ok=True)
if platform.system() == 'Windows':
    for name, script, _comment in launchers:
        created = create_windows_shortcut(name, script) or write_bat(name, script)
        print(f'Created {created}')
    # Windows only: upgrades the installed multi-user server (needs the server install; harmless elsewhere).
    update = create_powershell_shortcut(UPDATE_NAME, UPDATE_SCRIPT)
    print(f'Created {update}' if update else f'Could not create the {UPDATE_NAME} shortcut')
    # Windows-only PowerShell shortcuts: the Financial Insight server controls and the remote (multi-user) server pages.
    for name, script, extra, keep_open in POWERSHELL_SHORTCUTS:
        made = create_powershell_shortcut(name, script, extra, keep_open)
        print(f'Created {made}' if made else f'Could not create the {name} shortcut')
elif platform.system() == 'Darwin':
    for name, script, _comment in launchers:
        target = DESKTOP / f'{name}.command'
        target.write_text(f'#!/bin/bash\ncd "{ROOT}"\n{PY} "{script}"\n', encoding='utf-8')
        target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f'Created {target}')
else:
    for name, script, comment in launchers:
        target = DESKTOP / f'{name}.desktop'
        target.write_text(f'[Desktop Entry]\nType=Application\nName={name}\nComment={comment}\nExec={PY} "{script}"\nIcon={ROOT / "frontend" / "assets" / "retirement_planner.svg"}\nTerminal=true\nCategories=Office;Finance;\n', encoding='utf-8')
        target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f'Created {target}')
