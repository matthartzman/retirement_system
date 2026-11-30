"""tools/dependency_audit.py: finding extraction, severity floor and the dated ignore list."""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import dependency_audit as audit  # noqa: E402

TODAY = dt.date(2026, 11, 30)

PIP_REPORT = {
    "dependencies": [
        {"name": "cryptography", "version": "45.0.7", "vulns": [
            {"id": "PYSEC-2026-35", "fix_versions": ["46.0.6"], "aliases": ["GHSA-aaaa-bbbb-cccc"]},
        ]},
        {"name": "numpy", "version": "2.5.5", "vulns": []},
    ],
}

NPM_REPORT = {
    "auditReportVersion": 2,
    "vulnerabilities": {
        "lodash": {"name": "lodash", "severity": "high", "via": [
            {"source": 1, "name": "lodash", "title": "Prototype pollution", "severity": "high",
             "url": "https://github.com/advisories/GHSA-p6mc-m468-83gw", "range": "<4.17.21"},
        ]},
        "parent": {"name": "parent", "severity": "high", "via": ["lodash"]},  # inherited: not a second finding
        "minimist": {"name": "minimist", "severity": "moderate", "via": [
            {"source": 2, "name": "minimist", "title": "Moderate issue", "severity": "moderate",
             "url": "https://github.com/advisories/GHSA-xvch-5gv4-984h", "range": "<1.2.6"},
        ]},
    },
}


def _ignores(tmp_path: Path, entries: list[dict]) -> Path:
    path = tmp_path / "ignores.json"
    path.write_text(json.dumps({"ignores": entries}), encoding="utf-8")
    return path


def _entry(**over) -> dict:
    base = {"ecosystem": "pip", "id": "PYSEC-2026-35", "package": "cryptography",
            "reason": "no wheel yet", "expires": "2027-01-15"}
    return {**base, **over}


def test_pip_findings_list_every_advisory_with_aliases():
    findings = audit.pip_findings(PIP_REPORT)
    assert [(f.package, f.ids) for f in findings] == [("cryptography", ("PYSEC-2026-35", "GHSA-aaaa-bbbb-cccc"))]


def test_npm_findings_respect_the_severity_floor_and_skip_inherited_entries():
    high = audit.npm_findings(NPM_REPORT, "high")
    assert [(f.package, f.ids) for f in high] == [("lodash", ("GHSA-P6MC-M468-83GW",))]
    assert len(audit.npm_findings(NPM_REPORT, "moderate")) == 2


def test_an_active_ignore_matches_by_id_or_alias(tmp_path):
    findings = audit.pip_findings(PIP_REPORT)
    for ident in ("PYSEC-2026-35", "ghsa-aaaa-bbbb-cccc"):
        ignores, problems = audit.load_ignores(_ignores(tmp_path, [_entry(id=ident)]), TODAY)
        failing, ignored = audit.split_ignored(findings, ignores)
        assert (problems, failing, len(ignored)) == ([], [], 1)


def test_an_ignore_for_the_other_ecosystem_does_not_apply(tmp_path):
    ignores, _ = audit.load_ignores(_ignores(tmp_path, [_entry(ecosystem="npm")]), TODAY)
    failing, _ = audit.split_ignored(audit.pip_findings(PIP_REPORT), ignores)
    assert len(failing) == 1


def test_expired_far_future_and_incomplete_ignores_are_problems(tmp_path):
    entries = [
        _entry(expires="2026-11-29"),                      # expired yesterday
        _entry(id="PYSEC-X", expires="2027-06-01"),         # more than 90 days out
        _entry(id="PYSEC-Y", reason=""),                    # no reason
        _entry(id="PYSEC-Z", expires="soon"),               # bad date
    ]
    ignores, problems = audit.load_ignores(_ignores(tmp_path, entries), TODAY)
    assert ignores == {}
    assert len(problems) == 4
    assert "expired" in problems[0]
    failing, _ = audit.split_ignored(audit.pip_findings(PIP_REPORT), ignores)
    assert len(failing) == 1  # the expired ignore no longer hides the finding


def test_the_committed_ignore_list_is_valid():
    _, problems = audit.load_ignores(audit.IGNORES_FILE, dt.date.today())
    assert problems == []
