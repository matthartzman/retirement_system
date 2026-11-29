"""Content-hashed script and style URLs at build time (system review 2026-11-28, W3-04): tools/stamp_asset_urls.py."""
from __future__ import annotations

from pathlib import Path

from tools import stamp_asset_urls as sau

ROOT = Path(__file__).resolve().parents[1]


def _tree(tmp_path: Path) -> Path:
    (tmp_path / "js").mkdir()
    (tmp_path / "css").mkdir()
    (tmp_path / "js" / "a.js").write_text("one\n", encoding="utf-8")
    (tmp_path / "css" / "b.css").write_text("body{}\n", encoding="utf-8")
    return tmp_path


def test_local_refs_get_the_content_hash_and_everything_else_is_untouched(tmp_path):
    root = _tree(tmp_path)
    html = ('<script type="module" src="js/a.js?v=7"></script><link rel="stylesheet" href="css/b.css">'
            '<script src="js/missing.js"></script><a href="https://example.test/js/a.js">x</a>')
    out = sau.stamp_html(html, root)
    h = sau.asset_hash(root / "js" / "a.js")
    assert len(h) == 12
    assert f'src="js/a.js?v={h}"' in out
    assert f'href="css/b.css?v={sau.asset_hash(root / "css" / "b.css")}"' in out
    assert 'src="js/missing.js"' in out and "https://example.test/js/a.js" in out
    assert sau.stamp_html(out, root) == out  # idempotent


def test_a_changed_file_gets_a_new_url_and_line_endings_do_not_matter(tmp_path):
    root = _tree(tmp_path)
    before = sau.asset_hash(root / "js" / "a.js")
    (root / "js" / "a.js").write_bytes(b"one\r\n")
    assert sau.asset_hash(root / "js" / "a.js") == before
    (root / "js" / "a.js").write_text("two\n", encoding="utf-8")
    assert sau.asset_hash(root / "js" / "a.js") != before


def test_source_pages_carry_no_hand_written_version_and_the_build_stamps_every_script(tmp_path):
    assert sau.main(["--check"]) == 0
    written = sau.write_stamped(tmp_path)
    index = next(p for p in written if p.name == "index.html").read_text(encoding="utf-8")
    assert index.count("<script") == index.count("?v=") - index.count("<link")  # every script and stylesheet
    assert "?v=" in index


def test_the_pyinstaller_spec_bundles_the_stamped_pages():
    spec = (ROOT / "retirement_planner.spec").read_text(encoding="utf-8")
    assert "write_stamped" in spec and '("frontend",        "frontend")' not in spec
