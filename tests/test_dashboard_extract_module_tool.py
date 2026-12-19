"""Guards the safety rails of tools/js_codemod/extract_module.mjs.

That codemod moves top-level declarations out of frontend/js/dashboard.js into
a new ES module. Its correctness is enforced at runtime by a round-trip check
it performs on every invocation (see the tool's own header). What THIS file
guards is the set of refusals -- the cases where the tool must abort rather
than produce a plausible-looking but broken split. Those rails are the part
most likely to be quietly deleted by a future edit, because removing them makes
the tool "work" on inputs it should reject.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "js_codemod" / "extract_module.mjs"
DASHBOARD_JS = ROOT / "frontend" / "js" / "dashboard.js"
CENSUS_REPORT = ROOT / "tools" / "js_codemod" / "census_report.json"


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", str(TOOL), *args], cwd=ROOT, text=True, capture_output=True, timeout=120
    )


def test_tool_exists():
    assert TOOL.is_file()


def test_unknown_name_is_refused():
    before = DASHBOARD_JS.read_bytes()
    result = _run("--names", "thisFunctionDoesNotExistAnywhere", "--out",
                  "frontend/js/dashboard_decomp_should_not_exist.js", "--check")
    assert result.returncode != 0, result.stdout + result.stderr
    assert "not a top-level declaration" in (result.stdout + result.stderr)
    assert DASHBOARD_JS.read_bytes() == before
    assert not (ROOT / "frontend" / "js" / "dashboard_decomp_should_not_exist.js").exists()


def test_reassigned_function_is_refused():
    """renderMain is monkey-patched by other leaf modules as a decorator chain,
    so it needs the reassignable-let + get/set accessor treatment that
    convert_dashboard.mjs applies inside dashboard.js. This tool does not
    reproduce that for a target module, so it must refuse rather than emit a
    plain `export function renderMain` that silently breaks the chain."""
    census = json.loads(CENSUS_REPORT.read_text(encoding="utf-8"))
    assert "renderMain" in census["reassigned_functions"]
    before = DASHBOARD_JS.read_bytes()
    result = _run("--names", "renderMain", "--out",
                  "frontend/js/dashboard_decomp_should_not_exist.js", "--check")
    assert result.returncode != 0, result.stdout + result.stderr
    assert "reassigned" in (result.stdout + result.stderr).lower()
    assert DASHBOARD_JS.read_bytes() == before


def test_duplicate_name_is_refused():
    result = _run("--names", "renderLiabilitiesTable,renderLiabilitiesTable", "--out",
                  "frontend/js/dashboard_decomp_should_not_exist.js", "--check")
    assert result.returncode != 0, result.stdout + result.stderr
    assert "duplicate" in (result.stdout + result.stderr).lower()


def test_check_mode_round_trips_real_functions_without_writing():
    """End-to-end proof that the transform is lossless, run against whatever
    functions dashboard.js actually has right now.

    The two names are picked from the census at runtime rather than hardcoded,
    so this test keeps working after future extraction passes remove any
    particular function. It exercises the full pipeline -- splice out, write the
    module, read the module back, reconstruct the original from it -- and the
    tool exits non-zero if the reconstruction is not byte-identical.
    """
    census = json.loads(CENSUS_REPORT.read_text(encoding="utf-8"))
    reassigned = set(census["reassigned_functions"])
    candidates = [n for n in census["functions"] if n not in reassigned][:2]
    assert len(candidates) == 2

    before = DASHBOARD_JS.read_bytes()
    out_rel = "frontend/js/dashboard_decomp_check_only_tmp.js"
    result = _run("--names", ",".join(candidates), "--out", out_rel, "--check")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "CHECK PASSED" in result.stdout
    assert DASHBOARD_JS.read_bytes() == before, "check mode must not modify dashboard.js"
    assert not (ROOT / out_rel).exists(), "check mode must not leave its output file behind"


def test_check_mode_never_writes_inside_the_scanned_js_folder(tmp_path):
    """Other tests list frontend/js/*.js while this one runs (pytest -n), so even
    a short-lived temp file there can vanish between their listing and their read."""
    census = json.loads(CENSUS_REPORT.read_text(encoding="utf-8"))
    name = next(n for n in census["functions"] if n not in set(census["reassigned_functions"]))
    log = tmp_path / "writes.log"
    spy = tmp_path / "spy.cjs"
    spy.write_text(
        'const fs = require("node:fs");\n'
        "const write = fs.writeFileSync;\n"
        "fs.writeFileSync = (file, ...rest) => {\n"
        f"  write({json.dumps(str(log))}, String(file) + '\\n', {{flag: 'a'}});\n"
        "  return write(file, ...rest);\n"
        "};\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        ["node", "--require", str(spy), str(TOOL), "--names", name,
         "--out", "frontend/js/dashboard_decomp_check_only_tmp.js", "--check"],
        cwd=ROOT, text=True, capture_output=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    written = [Path(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert written, "the spy saw no writes, so this test proves nothing"
    assert not [p for p in written if p.is_relative_to(ROOT / "frontend")], written
    assert not [p for p in written if p.exists()], "check mode left its temp file behind"


def test_check_mode_leaves_no_temp_files():
    tmp_leftovers = list((ROOT / "frontend" / "js").glob("*check-tmp*"))
    assert tmp_leftovers == [], f"temp files left behind: {tmp_leftovers}"
