"""tools/release_manifest.py: the SHA-256 manifest written at build time catches every kind of tampering."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import release_manifest as rm  # noqa: E402


def _bundle(tmp_path: Path) -> Path:
    folder = tmp_path / "retirement_planner"
    (folder / "_internal").mkdir(parents=True)
    (folder / "retirement_planner.exe").write_bytes(b"MZ fake exe")
    (folder / "_internal" / "base_library.zip").write_bytes(b"zip bytes")
    return folder


def test_written_manifest_verifies_and_uses_sha256sum_format(tmp_path):
    folder = _bundle(tmp_path)
    manifest = rm.write_tree_manifest(folder)
    assert manifest == folder / "SHA256SUMS.txt"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    exe_hash = hashlib.sha256(b"MZ fake exe").hexdigest()
    assert lines == sorted(lines)
    assert f"{exe_hash}  retirement_planner.exe" in lines
    assert "_internal/base_library.zip" in lines[0]  # posix separators
    assert rm.verify_manifest(manifest) == []
    assert rm.main(["verify", str(manifest)]) == 0


def test_changed_missing_and_unlisted_files_fail(tmp_path):
    folder = _bundle(tmp_path)
    manifest = rm.write_tree_manifest(folder)
    (folder / "retirement_planner.exe").write_bytes(b"MZ tampered")
    (folder / "_internal" / "base_library.zip").unlink()
    (folder / "_internal" / "planted.dll").write_bytes(b"x")
    problems = rm.verify_manifest(manifest)
    assert problems == ["missing: _internal/base_library.zip", "changed: retirement_planner.exe",
                        "unlisted: _internal/planted.dll"]
    assert rm.main(["verify", str(manifest)]) == 1


def test_a_per_file_manifest_ignores_neighbours_but_catches_a_changed_zip(tmp_path):
    zip_path = tmp_path / "package.zip"
    zip_path.write_bytes(b"release zip")
    (tmp_path / "unrelated.txt").write_text("not part of the release", encoding="utf-8")
    manifest = rm.write_files_manifest(tmp_path / "package.zip.sha256", [zip_path])
    assert rm.verify_manifest(manifest) == []
    zip_path.write_bytes(b"swapped zip")
    assert rm.verify_manifest(manifest) == ["changed: package.zip"]


def test_a_malformed_manifest_is_rejected(tmp_path):
    bad = tmp_path / "SHA256SUMS.txt"
    bad.write_text("not-a-hash file.exe\n", encoding="utf-8")
    try:
        rm.parse_manifest(bad)
    except ValueError as exc:
        assert "SHA256SUMS.txt:1" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("malformed manifest accepted")
