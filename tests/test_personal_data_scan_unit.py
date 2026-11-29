"""tools/check_personal_data.py finds personal data and never prints it (system review 2026-11-28, W1-10).

Every sample below is fictional and assembled at run time, so this file does not trip the scan itself.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("check_personal_data", ROOT / "tools" / "check_personal_data.py")
cpd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cpd)

USER_PATH = "C:" + "\\Users\\" + "JaneQPublic" + "\\Documents\\plan.rpx"
HOME_PATH = "/" + "home/" + "janeq" + "/plans/x.rpx"
EMAIL = "jane.q" + "@" + "mailbox" + ".net"
PHONE = "Call 312" + "-555-" + "0199 today"
SSN = "SSN 123" + "-45-" + "6789"
STREET = "Lives at 4821 " + "Elmwood Avenue"


def kinds(text: str, listed=()):
    return [k for _, k in cpd.scan_text(text, list(listed))]


def test_each_pattern_finds_its_kind():
    assert kinds(USER_PATH) == ["user-profile path"]
    assert kinds(HOME_PATH) == ["home path"]
    assert kinds(EMAIL) == ["e-mail address"]
    assert kinds(PHONE) == ["phone number"]
    assert kinds(SSN) == ["SSN"]
    assert kinds(STREET) == ["street address"]


def test_placeholders_and_example_domains_are_not_hits():
    for text in ("C:" + "\\Users\\someone\\x", "C:/Users/x/OneDrive", "/home/x/Dropbox", "gate-test@example.invalid",
                 "ops@example.com", "114 Main St Springfield", "version 1.2.3-45-6789abc"):
        assert kinds(text) == [], text


def test_listed_identifiers_match_whole_words_case_insensitively():
    listed = [re.compile(r"(?<![\w])" + re.escape("Quixote") + r"(?![\w])", re.I)]
    assert kinds("Don QUIXOTE rides", listed) == ["listed identifier"]
    assert kinds("quixotesque", listed) == []


def test_marker_exempts_a_line():
    assert kinds(USER_PATH + "  # pii-scan: ok") == []


def test_cli_fails_above_the_ceiling_and_never_prints_the_value(tmp_path, monkeypatch, capsys):
    (tmp_path / "doc.md").write_text(f"one\n{USER_PATH}\n{EMAIL}\n", encoding="utf-8")
    monkeypatch.setattr(cpd, "ROOT", tmp_path)
    monkeypatch.setattr(cpd, "tracked_files", lambda: ["doc.md"])
    monkeypatch.setenv("PERSONAL_DATA_LIST", str(tmp_path / "absent.txt"))
    assert cpd.main(["--max", "1"]) == 1
    out = capsys.readouterr().out
    assert "doc.md:2: user-profile path" in out and "doc.md:3: e-mail address" in out
    assert "JaneQPublic" not in out and EMAIL not in out
    assert cpd.main(["--max", "2", "--quiet"]) == 0
    assert cpd.main(["--max", "5", "--quiet"]) == 0 and "Lower the ceiling" in capsys.readouterr().out
