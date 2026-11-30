#!/usr/bin/env python3
"""Fail on any known-vulnerable dependency pin (pip locks and npm), minus a dated ignore list.

    python tools/dependency_audit.py            # both ecosystems (what CI's dependency-audit job runs)
    python tools/dependency_audit.py --pip      # pip only: pip-audit on every *.lock file
    python tools/dependency_audit.py --npm      # npm only: npm audit, high and critical

pip: ``pip-audit --require-hashes --disable-pip`` reads each hash-locked file directly, so nothing is
installed. Every advisory fails (pip-audit reports no severity). npm: ``npm audit --json``; advisories
of severity ``high`` or above fail (``--npm-level`` changes the floor).

Ignores live in ``tools/dependency_audit_ignores.json``. Each entry names the ecosystem, advisory id,
package, reason and an ``expires`` date no more than 90 days out. An expired or malformed entry fails
the audit, so an ignore is a dated decision, never a permanent mute.

Exit codes: 0 clean, 1 unignored vulnerabilities or a bad ignore entry, 2 the audit tool itself failed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORES_FILE = ROOT / "tools" / "dependency_audit_ignores.json"
LOCK_FILES = ("requirements-dev.lock", "requirements-build.lock")  # requirements.lock is a subset of -dev
MAX_IGNORE_DAYS = 90
NPM_LEVELS = ("info", "low", "moderate", "high", "critical")
GHSA_RE = re.compile(r"GHSA(?:-[0-9a-z]{4}){3}", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    ecosystem: str
    package: str
    version: str
    ids: tuple[str, ...]  # advisory id first, then aliases
    detail: str

    def label(self) -> str:
        return f"[{self.ecosystem}] {self.package} {self.version}: {', '.join(self.ids)} {self.detail}".rstrip()


def load_ignores(path: Path, today: dt.date) -> tuple[dict[tuple[str, str], dict], list[str]]:
    """Return (active ignores keyed by (ecosystem, upper-case id), problems)."""
    if not path.exists():
        return {}, []
    data = json.loads(path.read_text(encoding="utf-8"))
    active: dict[tuple[str, str], dict] = {}
    problems: list[str] = []
    for n, entry in enumerate(data.get("ignores", []), start=1):
        missing = [k for k in ("ecosystem", "id", "package", "reason", "expires") if not entry.get(k)]
        if missing:
            problems.append(f"ignore #{n} is missing {', '.join(missing)}")
            continue
        if entry["ecosystem"] not in ("pip", "npm"):
            problems.append(f"ignore #{n} ({entry['id']}) has unknown ecosystem {entry['ecosystem']!r}")
            continue
        try:
            expires = dt.date.fromisoformat(entry["expires"])
        except ValueError:
            problems.append(f"ignore #{n} ({entry['id']}) has a bad expires date {entry['expires']!r}")
            continue
        if expires < today:
            problems.append(f"ignore #{n} ({entry['id']}, {entry['package']}) expired on {expires}; "
                            "upgrade, or re-decide and re-date it")
            continue
        if (expires - today).days > MAX_IGNORE_DAYS:
            problems.append(f"ignore #{n} ({entry['id']}) expires {expires}, more than {MAX_IGNORE_DAYS} days out")
            continue
        active[(entry["ecosystem"], entry["id"].upper())] = entry
    return active, problems


def pip_findings(report: dict) -> list[Finding]:
    """Findings from one ``pip-audit --format json`` report."""
    out: list[Finding] = []
    for dep in report.get("dependencies", []):
        for vuln in dep.get("vulns", []):
            fixes = ", ".join(vuln.get("fix_versions") or []) or "none"
            out.append(Finding("pip", dep["name"], dep.get("version", "?"),
                               (vuln["id"], *vuln.get("aliases", [])), f"(fixed in: {fixes})"))
    return out


def npm_findings(report: dict, level: str) -> list[Finding]:
    """Advisories at or above ``level`` from one ``npm audit --json`` report (auditReportVersion 2)."""
    floor = NPM_LEVELS.index(level)
    seen: set[tuple[str, str]] = set()
    out: list[Finding] = []
    for name, vuln in (report.get("vulnerabilities") or {}).items():
        for via in vuln.get("via", []):
            if not isinstance(via, dict):  # a string: inherited from another entry, reported there
                continue
            severity = via.get("severity", vuln.get("severity", "info"))
            if NPM_LEVELS.index(severity) < floor:
                continue
            match = GHSA_RE.search(via.get("url", ""))
            advisory = match.group(0).upper() if match else f"NPM-{via.get('source', '?')}"
            if (advisory, via.get("name", name)) in seen:
                continue
            seen.add((advisory, via.get("name", name)))
            out.append(Finding("npm", via.get("name", name), via.get("range", "?"), (advisory,),
                               f"{severity}: {via.get('title', '')}"))
    return out


def split_ignored(findings: list[Finding], ignores: dict) -> tuple[list[Finding], list[Finding]]:
    failing, ignored = [], []
    for f in findings:
        (ignored if any((f.ecosystem, i.upper()) in ignores for i in f.ids) else failing).append(f)
    return failing, ignored


def _run_json(cmd: list[str]) -> dict | None:
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          shell=sys.platform == "win32" and cmd[0] == "npm")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        print(f"audit tool failed (exit {proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()}", file=sys.stderr)
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pip", action="store_true", help="audit the pip locks only")
    parser.add_argument("--npm", action="store_true", help="audit npm only")
    parser.add_argument("--npm-level", choices=NPM_LEVELS, default="high")
    args = parser.parse_args(argv)
    do_pip = args.pip or not args.npm
    do_npm = args.npm or not args.pip

    ignores, problems = load_ignores(IGNORES_FILE, dt.date.today())
    findings: list[Finding] = []
    if do_pip:
        for lock in LOCK_FILES:
            report = _run_json([sys.executable, "-m", "pip_audit", "-r", lock, "--require-hashes",
                                "--disable-pip", "--progress-spinner", "off", "--format", "json"])
            if report is None:
                return 2
            print(f"pip-audit {lock}: {len(report.get('dependencies', []))} pins checked")
            findings += pip_findings(report)
    if do_npm:
        report = _run_json(["npm", "audit", "--json"])
        if report is None:
            return 2
        print(f"npm audit: {report.get('metadata', {}).get('dependencies', {}).get('total', '?')} packages checked")
        findings += npm_findings(report, args.npm_level)

    failing, ignored = split_ignored(findings, ignores)
    for f in ignored:
        print(f"IGNORED  {f.label()}")
    for f in failing:
        print(f"VULNERABLE  {f.label()}")
    for p in problems:
        print(f"BAD IGNORE  {p}")
    if failing or problems:
        print(f"\nDependency audit FAILED: {len(failing)} vulnerable, {len(problems)} ignore-list problem(s). "
              "Upgrade within the lock (tools/lock_requirements.py --upgrade-package NAME) or add a dated "
              "ignore to tools/dependency_audit_ignores.json.")
        return 1
    print(f"\nDependency audit clean ({len(ignored)} ignored).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
