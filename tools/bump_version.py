"""Bump the release version across all surfaces in one command.

Usage:
    python tools/bump_version.py 11

What it does:
    1. Updates src/version.py  VERSION = '<new>'
    2. Updates frontend/index.html  <span>OLD</span> → <span>NEW</span>
    2b. Updates frontend/admin.html  "Retirement System v<OLD>" → "...v<NEW>"
        (a separate page from index.html, easy to miss -- found 2026-09-04)
    2c. Updates package.json, package-lock.json and pyproject.toml to <NEW>.0.0
    2d. Updates every "Retirement System v<OLD>" banner (any case) in src/,
        frontend/, tools/, main.py and top-level documentation/*.md
    3. (removed in WP8.1: the version lives only in src/version.py, no data file carries it)
    4. Re-runs tools/check_version_surfaces.py --old-version <OLD>  (validates
       no stale "Retirement System v<OLD>" / User-Agent / version-badge text
       remains anywhere in src/, frontend/, tools/, top-level documentation/*.md,
       or a hardcoded absolute workspace path in tests/ -- in addition to that
       script's own fixed historical v7/v8-era token check)
    6. Reports (does not rename) any hardcoded "name_v<OLD>"-style filename or
       schema-identifier literal found in src/, frontend/, tools/, tests/ --
       e.g. "retirement_system_v10.db", "tax_law_v10.json" -- since such a
       rename can mean moving live user data and is not something to do
       unattended. See detect_hardcoded_version_filenames()'s docstring.
    7. Updates the "version" field of tests/fixtures/results_model_v10_contract.json
       (its contract test asserts it equals VERSION), and reminds you to
       regenerate the rest of that fixture if the results model schema changed

Ticket 288 -- optional workspace folder rename
-----------------------------------------------
The workspace folder itself (named "Version <N>") is a separate surface this
script did not know about. Two more flags handle it, deliberately split into a
safe half and a dangerous half:

    --sweep-folder-refs [--apply] [--include-history] [--folder-name NAME]
        Rewrites literal "Version <old>" text across the codebase to the new
        folder name. Dry-run by default -- prints every file and line that
        would change; nothing is written until --apply is also passed. This
        half is ordinary text editing, ships independently of any rename, and
        is exactly as reversible as any other commit (`git checkout --`).

    --rename-folder --apply
        Actually moves the directory on disk. Requires --apply explicitly
        (deliberately not implied by the ordinary sweep --apply, since this
        one can sever an open editor, a running server, or this very worktree
        if run carelessly). Runs preflight checks, then launches a PowerShell
        helper in its own window and exits immediately -- see rename_folder_out_of_
        process()'s docstring for why an in-process rename cannot work on
        Windows.

Swept vs. excluded roots (decision, not a config default -- read this before
wondering why a report didn't update): historical plans and dated review
reports are records of what was true when they were written; rewriting a `cd
"C:/.../Version 12"` command inside a 2026-07-18 report would falsify that
record, not fix it. So the default sweep covers only roots where a stale path
is a live bug, not a historical fact:

    Swept by default:   src/, frontend/, tools/, launchers/, .claude/,
                         documentation/*.md (top-level only -- computed at run
                         time by _top_level_doc_md_files(), not a fixed list,
                         and excluding any file named like a changelog or a
                         one-time migration's completion summary -- those are
                         dated records wherever they happen to live, same
                         reasoning as the two excluded directories below)
    Excluded by default: documentation/archive/ (covers the former
                         documentation/reports/ and docs/superpowers/plans/,
                         both now nested under it), dist/, build/, node_modules/,
                         output/, saved_plans/, tests/ (see next paragraph)

--include-history adds the three excluded documentation roots back in, for the
rare case where every historical path genuinely should move too.

tests/ is deliberately NEVER part of this sweep, on purpose, not as an
oversight: a test fixture can legitimately contain a literal old-path string
as the very thing it is testing (see tests/test_bump_version_folder_rename.py
itself), and blindly rewriting "Version <old>" inside such a fixture would
corrupt the test rather than fix a real reference. What tests/ needs instead
is a narrow regression guard against one specific, previously-real failure
mode -- a hardcoded absolute "C:\\...\\Version <old>" workspace path that
breaks the moment the folder is renamed (documentation/reference/GOLDEN_MASTER_CHANGELOG.md
records 33 test files once doing exactly this). That narrow check lives in
check_version_surfaces.py's --old-version path, not here.

Manual verification checklist (NOT run in CI -- an integration test here would
move the checkout the test runner is executing out from under itself):
    1. python tools/bump_version.py <N> --sweep-folder-refs --apply
    2. Review the diff, commit it.
    3. python tools/bump_version.py <N> --rename-folder --apply
       (or re-run with just --rename-folder --apply once the version bump and
       sweep are already committed, since bump()/sweep are idempotent no-ops
       once applied)
       Close every editor, terminal and Claude Code session open in the folder
       first. Preflight names a process whose command line points into the
       folder, but cannot see one that merely has it as its working directory.
       Run it from a terminal outside the folder, using the script's absolute
       path. The helper window shows the scheduled jobs it will re-point,
       retries the move while something briefly holds a file, and waits for
       Enter if it still fails.
    4. Confirm the folder moved to the new path, then run `git worktree repair`
       from it: linked worktrees under .claude/worktrees/ keep absolute links
       to the old path until repaired.
    5. Relaunch via <new path>\\launchers\\START_APP.bat -- confirm the app boots.
    6. Confirm tools/backup_to_onedrive.py writes its archive under the new
       "Version <N>" prefix, not the old one.
    7. Re-run tools/INSTALL_DESKTOP_ICON.py from the new location -- the old
       desktop shortcut holds an absolute path into the now-gone folder.
    8. Scheduled jobs: after the move the helper runs
       tools/launchers/repoint_scheduled_tasks.ps1 -Apply, which re-points every
       Windows scheduled task (Monarch extract and import, trends log and server,
       reporter startup, main sync) and every Claude scheduled job that names the
       old folder. A task registered from an admin prompt, or one that runs
       whether or not you are signed in, cannot be changed from a normal prompt:
       the helper lists those with the registration script to re-run in an
       elevated PowerShell. To check or redo it by hand:
         tools\\launchers\\repoint_scheduled_tasks.ps1 -Old <old path> -New <new path> [-Apply]
"""
from __future__ import annotations
import argparse, os, re, subprocess, sys, tempfile
from pathlib import Path

# Same fix as main.py's (2026-09-03): Windows defaults stdout/stderr to
# cp1252, and this script's own module docstring uses "->" as U+2192 -- run
# standalone (as this tool always is; it never goes through main.py's own
# reconfigure), `--help`'s argparse output crashes with UnicodeEncodeError
# before printing anything. Found while verifying this exact tool during the
# 2026-09-04 comprehensiveness audit.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

ROOT = Path(__file__).resolve().parents[1]

# Same binary-suffix skip list as check_version_surfaces.py:26 -- a folder-name
# sweep has no more business rewriting a .db or .xlsx than a version sweep does.
BINARY_SUFFIXES = {'.pyc', '.pyo', '.png', '.jpg', '.jpeg', '.ico', '.svg', '.db', '.xlsx', '.pdf', '.zip'}

# documentation/*.md filenames that are dated records by nature (a
# changelog, a one-time migration's completion summary) even though they
# live at the top level rather than under reports/ or archive/ -- rewriting
# a `cd "C:/.../Version 12"` line inside one would falsify that record, same
# reasoning as the two directories below. New files matching this naming
# convention are excluded automatically; this is a name-pattern check, not a
# one-off allowlist that needs a new entry per file.
DOC_HISTORY_NAME_PATTERNS = [r'CHANGELOG', r'COMPLETION_SUMMARY']


# Directories no sweep descends into: other checkouts of this repo
# (.claude/worktrees/<name>/ -- found 2026-11-30, the folder sweep covers
# .claude/ and would have rewritten files in every nested worktree),
# dependencies and caches.
SWEEP_PRUNE_DIRS = {'worktrees', 'node_modules', '__pycache__', '.git'}


def _iter_sweep_files(base: Path):
    """Files under ``base`` (or ``base`` itself), pruning SWEEP_PRUNE_DIRS."""
    if base.is_file():
        yield base
        return
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in SWEEP_PRUNE_DIRS)
        for name in sorted(filenames):
            yield Path(dirpath) / name


def _is_history_named_doc(path: Path) -> bool:
    return any(re.search(pat, path.name) for pat in DOC_HISTORY_NAME_PATTERNS)


def _top_level_doc_md_files(doc_dir: Path | None = None) -> list[Path]:
    """documentation/*.md at the top level only (not reports/archive
    subdirs, which are separately excluded below), minus history-named
    files. Computed at call time, not a static list, so a doc added after
    this script was written is swept without needing this file edited too --
    found 2026-09-04: a single hardcoded `documentation/CONTRIBUTING.md` entry let
    documentation/archive/F0_F1_F2_COMPLETION_SUMMARY.md and
    documentation/reference/GOLDEN_MASTER_CHANGELOG.md's own "Version 12" text sit in
    neither the sweep nor the history exclusion -- a real gap, though both
    of those two turned out to belong in the exclusion above once actually
    looked at, not the sweep.

    ``doc_dir`` is injectable for unit testing against a tmp_path fixture
    instead of this repo's real documentation/ folder."""
    doc_dir = doc_dir if doc_dir is not None else ROOT / 'documentation'
    if not doc_dir.exists():
        return []
    return sorted(p for p in doc_dir.glob('*.md') if p.is_file() and not _is_history_named_doc(p))


def _default_sweep_roots() -> list[Path]:
    """Step 6.1's "safe half" -- ships independently of any rename. Kept
    separate from the "excluded" roots below: this list IS the sweep; the
    exclusions are just what --include-history adds back in, not a second
    filter on top of it. A function (not a static list) so
    _top_level_doc_md_files()'s glob picks up docs added after this script
    was written."""
    return [
        ROOT / 'src',
        ROOT / 'frontend',
        ROOT / 'tools',
        ROOT / 'launchers',
        ROOT / '.claude',
        *_top_level_doc_md_files(),
    ]


# Added to the sweep only when --include-history is passed. Excluded by
# default because these are dated records of what was true at the time --
# see the module docstring.
HISTORY_ROOTS = [
    ROOT / 'documentation' / 'archive',
]


def fail(msg: str) -> None:
    print(f'ERROR: {msg}', file=sys.stderr)
    sys.exit(1)


# Roots scanned for the "name_v<N>"-style filename/identifier convention --
# same idea as _default_sweep_roots() but including tests/ (fixture data can
# reference a real data filename constant, unlike the folder-name sweep
# where tests/ is excluded because its fixtures are ABOUT literal old-path
# strings, not usages of one).
FILENAME_SCAN_ROOTS = [ROOT / 'src', ROOT / 'frontend', ROOT / 'tools', ROOT / 'tests']


def detect_hardcoded_version_filenames(
    old_version: str, *, roots: list[Path] | None = None,
) -> list[tuple[Path, int, str]]:
    """Find "name_v<old_version>"-style tokens in source -- the
    underscore-plus-v convention used for a hardcoded filename or a data-
    format schema identifier (e.g. "retirement_system_v10.db",
    "tax_law_v10.json", the JSON schema string "tax_law_v10"), as opposed to
    the "Version <N>" folder-name text (handled by sweep_folder_references)
    or the "Retirement System v<N>" / "RetirementPlanSystem/<N>" display
    strings (handled by bump() itself and checked by
    check_version_surfaces.py). Those three conventions cover every
    version-in-text pattern actually observed in this codebase as of the
    2026-09-04 audit that added this function; a fourth one showing up later
    means a fourth pattern belongs here, not a broadened existing one.

    Deliberately report-only -- see the caller in bump() for why an
    unattended rename of these is not safe to do automatically.
    """
    # NOTE: matching on "_v<N>" alone, not also requiring a separate bare
    # "\bv<N>\b" on the same line as an original draft of this function did.
    # That extra check was meant to reduce false positives but was actually
    # just wrong: regex \b does not fire between two word characters, and
    # "_" IS a word character, so "\bv10\b" never matches the "v10" inside
    # "retirement_system_v10" at all -- it only matched by coincidence on
    # lines that separately also had a bare, non-underscore-prefixed "v10"
    # elsewhere (e.g. tax_law.py's "version": "v10" default value). That
    # silently dropped the exact hits this function exists to find. Verified
    # by hand against config_backend.py/local_store.py/runtime_config.py/
    # monarch_autoimport_job.py's real "retirement_system_v10.db" literals
    # before fixing.
    underscore_pattern = re.compile(r'_v' + re.escape(old_version) + r'\b')
    hits: list[tuple[Path, int, str]] = []
    for base in (roots if roots is not None else FILENAME_SCAN_ROOTS):
        if not base.exists():
            continue
        for p in base.rglob('*'):
            if p.is_dir() or p.suffix.lower() in BINARY_SUFFIXES:
                continue
            # This module (and check_version_surfaces.py) describe the
            # "retirement_system_v10.db" / "tax_law_v10" examples by name in
            # their own comments/docstrings, which would otherwise self-match
            # forever and drown out real hits with noise about this tool
            # documenting itself.
            if p.name in {'bump_version.py', 'check_version_surfaces.py'}:
                continue
            try:
                text = p.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if underscore_pattern.search(line):
                    hits.append((p, i, line))
    return hits


def apply_admin_html_version(html: str, old_version: str, new_version: str) -> str:
    """Pure string transform, unit-testable without touching a real file (see
    tests/test_bump_version_folder_rename.py) -- only the exact "Retirement
    System v<N>" phrase is replaced (covers admin.html's <title> and <h1>),
    NOT its cache-busting query strings like "?v=vN-some-past-fix-name",
    which name a specific past fix and are not meant to track the current
    app version. Plain substring replacement, not regex, matching
    sweep_folder_references()'s own reasoning: "Retirement System v<N>"
    (with a space before the v) cannot appear as a substring of a
    "?v=vN-..." query string (no space there), so no special casing is
    needed to leave it alone."""
    html = html.replace(f'Retirement System v{old_version}', f'Retirement System v{new_version}')
    # W1-05 (ARC-006): the admin page's asset cache-busters track the app version, so a
    # stale browser cache cannot keep serving the previous release's admin.js / admin.css.
    return re.sub(r"(admin\.(?:css|js)\?v=)[^\"'\s>]*", r"\g<1>" + new_version, html)


def apply_package_json_version(text: str, new_version: str) -> str:
    """package.json's top-level "version" tracks the app version as <N>.0.0 (W1-05)."""
    return re.sub(r'("version"\s*:\s*")[^"]*(")', r'\g<1>' + new_version + r'.0.0\g<2>', text, count=1)


def apply_package_lock_version(text: str, new_version: str) -> str:
    """package-lock.json repeats package.json's version twice: at the top level and
    in the root package entry (``"packages": {"": {...}}``). Only those two move;
    dependency entries keep their own versions. Found 2026-11-30: the lockfile
    had stayed at 10.0.0 while package.json moved."""
    text = re.sub(r'\A(\{\s*"name"\s*:\s*"[^"]*",\s*"version"\s*:\s*")[^"]*(")',
                  r'\g<1>' + new_version + r'.0.0\g<2>', text, count=1)
    return re.sub(r'("packages"\s*:\s*\{\s*""\s*:\s*\{\s*"name"\s*:\s*"[^"]*",\s*"version"\s*:\s*")[^"]*(")',
                  r'\g<1>' + new_version + r'.0.0\g<2>', text, count=1)


def apply_contract_fixture_version(text: str, old_version: str, new_version: str) -> str:
    """The results-model contract fixture records the app version as ``"version": "<N>"``
    and its test asserts it equals VERSION. Only that field moves; the schema name
    (results_model_v10) is a separate version and stays (found 2026-11-30)."""
    return re.sub(r'("version"\s*:\s*")' + re.escape(old_version) + r'(")',
                  r'\g<1>' + new_version + r'\g<2>', text, count=1)


def apply_pyproject_version(text: str, new_version: str) -> str:
    """pyproject.toml's [project] version tracks the app version as <N>.0.0 (W1-05)."""
    return re.sub(r'(?m)^(version\s*=\s*")[^"]*(")', r'\g<1>' + new_version + r'.0.0\g<2>', text, count=1)


def apply_project_manifest_version(text: str, old_version: str, new_version: str) -> str:
    """Pure string transform, unit-testable without touching a real file --
    mirrors apply_admin_html_version's reasoning (finding DOC-202, system
    review 2026-09-07: PROJECT_MANIFEST.md's own "# Retirement Planning
    v<N> Project Manifest" heading was never in this script's replace-set,
    same gap admin.html had before item 3b). Only the exact heading phrase
    is replaced, not the "Generated: <date>" line below it -- an unrelated
    field this script does not own."""
    return re.sub(
        r'(# Retirement Planning )v' + re.escape(old_version) + r'( Project Manifest)',
        r'\g<1>v' + new_version + r'\g<2>',
        text,
    )


def apply_release_label_banners(text: str, old_version: str, new_version: str) -> str:
    """Rewrite a displayed "<product> System v<old>" banner to the new version.

    Matches the same case-insensitive ``system v<N>`` shape that
    check_version_surfaces.find_stale_banners() flags, so a bump fixes exactly
    what the validator would reject. Found 2026-11-30 by a trial 12 -> 15 bump:
    four file-header banners (roth_ui_build_guard.py, dashboard.css,
    pywebview_bridge.js, INSTALL_DESKTOP_ICON.py) were outside the replace-set
    and stopped the bump at its own validation step."""
    return re.sub(
        r'(?i)\b(system\s+v)' + re.escape(old_version) + r'\b',
        lambda m: m.group(1) + new_version,
        text,
    )


def _release_label_roots() -> list[Path]:
    """The surfaces check_version_surfaces.py scans for banners, plus the living top-level docs."""
    return [ROOT / 'src', ROOT / 'frontend', ROOT / 'tools', ROOT / 'main.py', *_top_level_doc_md_files()]


def sweep_release_labels(
    old_version: str, new_version: str, *, roots: list[Path] | None = None,
) -> list[Path]:
    """Apply apply_release_label_banners() to every text file under ``roots``.

    Skips binaries, undecodable files and the two version tools (their comments
    quote old banners as examples). Reads and writes with ``newline=''`` so a
    file keeps its own line endings. Returns the files that changed."""
    changed: list[Path] = []
    for base in (roots if roots is not None else _release_label_roots()):
        if not base.exists():
            continue
        for p in _iter_sweep_files(base):
            if p.suffix.lower() in BINARY_SUFFIXES:
                continue
            if p.name in {'bump_version.py', 'check_version_surfaces.py'}:
                continue
            try:
                with p.open(encoding='utf-8', newline='') as fh:
                    text = fh.read()
            except (UnicodeDecodeError, OSError):
                continue
            updated = apply_release_label_banners(text, old_version, new_version)
            if updated != text:
                with p.open('w', encoding='utf-8', newline='') as fh:
                    fh.write(updated)
                changed.append(p)
    return changed


def bump(new_version: str) -> str | None:
    """Bump the version across the usual surfaces. Returns the OLD version string
    (needed by --sweep-folder-refs/--rename-folder to know what to rewrite), or
    None if already at the target version and nothing was done."""
    new_version = new_version.strip()
    if not re.fullmatch(r'\d+', new_version):
        fail(f'Version must be a plain integer (e.g. 11), got: {new_version!r}')

    # 1. Read current version
    version_py = ROOT / 'src' / 'version.py'
    text = version_py.read_text(encoding='utf-8')
    m = re.search(r"VERSION\s*=\s*'(\d+)'", text)
    if not m:
        fail(f'Could not find VERSION = \'...\' in {version_py}')
    old_version = m.group(1)
    if old_version == new_version:
        print(f'Already at version {new_version}. Nothing to do.')
        return None
    print(f'Bumping {old_version} → {new_version}')

    # 2. src/version.py
    new_text = re.sub(r"VERSION\s*=\s*'\d+'", f"VERSION = '{new_version}'", text)
    version_py.write_text(new_text, encoding='utf-8')
    print(f'  updated {version_py.relative_to(ROOT)}')

    # 3. frontend/index.html
    html_path = ROOT / 'frontend' / 'index.html'
    html = html_path.read_text(encoding='utf-8')
    updated_html = html.replace(f'<span>{old_version}</span>', f'<span>{new_version}</span>')
    if updated_html == html:
        print(f'  WARNING: <span>{old_version}</span> not found in index.html — update manually')
    else:
        html_path.write_text(updated_html, encoding='utf-8')
        print(f'  updated {html_path.relative_to(ROOT)}')

    # 3b. frontend/admin.html -- a separate page with its own independent
    # "Retirement System v<N>" title/heading text (found 2026-09-04: this
    # page was not touched by any earlier version of this script, so the
    # admin console kept displaying a stale version forever after a bump).
    admin_html_path = ROOT / 'frontend' / 'admin.html'
    if admin_html_path.exists():
        admin_html = admin_html_path.read_text(encoding='utf-8')
        updated_admin_html = apply_admin_html_version(admin_html, old_version, new_version)
        if updated_admin_html == admin_html:
            print(f'  WARNING: "Retirement System v{old_version}" not found in admin.html — update manually')
        else:
            admin_html_path.write_text(updated_admin_html, encoding='utf-8')
            print(f'  updated {admin_html_path.relative_to(ROOT)}')

    # 3c. PROJECT_MANIFEST.md's own "# Retirement Planning v<N> Project
    # Manifest" heading (finding DOC-202, system review 2026-09-07: this
    # file, like admin.html before item 3b, was never in this script's
    # replace-set, so it kept reading "v11" a full version bump after the
    # rest of the app moved to v12). the root README.md's
    # heading is deliberately NOT tracked here -- DOC-202 also removed the
    # version number from it entirely, since the running app already
    # reports its own version and a second hardcoded copy is just another
    # thing to go stale.
    manifest_path = ROOT / 'documentation' / 'archive' / 'PROJECT_MANIFEST.md'
    if manifest_path.exists():
        manifest_text = manifest_path.read_text(encoding='utf-8')
        updated_manifest = apply_project_manifest_version(manifest_text, old_version, new_version)
        if updated_manifest == manifest_text:
            print(f'  WARNING: "Retirement Planning v{old_version} Project Manifest" not found in PROJECT_MANIFEST.md — update manually')
        else:
            manifest_path.write_text(updated_manifest, encoding='utf-8')
            print(f'  updated {manifest_path.relative_to(ROOT)}')

    # 3d. package.json and pyproject.toml carry the same version as <N>.0.0 (W1-05 / ARC-006).
    for _rel, _fn in (('package.json', apply_package_json_version),
                      ('package-lock.json', apply_package_lock_version),
                      ('pyproject.toml', apply_pyproject_version)):
        _path = ROOT / _rel
        if _path.exists():
            _text = _path.read_text(encoding='utf-8')
            _updated = _fn(_text, new_version)
            if _updated != _text:
                _path.write_text(_updated, encoding='utf-8', newline='')
                print(f'  updated {_rel}')

    # 3d-2. The results-model contract fixture's app-version field.
    _fixture = ROOT / 'tests' / 'fixtures' / 'results_model_v10_contract.json'
    if _fixture.exists():
        with _fixture.open(encoding='utf-8', newline='') as fh:
            _text = fh.read()
        _updated = apply_contract_fixture_version(_text, old_version, new_version)
        if _updated != _text:
            with _fixture.open('w', encoding='utf-8', newline='') as fh:
                fh.write(_updated)
            print(f'  updated {_fixture.relative_to(ROOT)}')

    # 3e. Every other "Retirement System v<old>" banner in src/, frontend/,
    # tools/, main.py and the living top-level docs (2026-11-30 trial bump).
    for _path in sweep_release_labels(old_version, new_version):
        print(f'  updated {_path.relative_to(ROOT)}')

    # 6. Validate version surfaces. --old-version makes this check dynamic
    # for THIS bump (leftover "Retirement System v<old>" text etc.), not just
    # the fixed historical v7/v8-era token list check_version_surfaces.py
    # started life with -- see that module's own comments for why a bare
    # "v<N>" token match is deliberately NOT used (too many false positives
    # against legitimate architecture-era comments like "for v11").
    print('\nValidating version surfaces...')
    r = subprocess.run(
        [sys.executable, 'tools/check_version_surfaces.py', '--old-version', old_version],
        cwd=ROOT, text=True, capture_output=True,
    )
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
        fail('check_version_surfaces.py found stale tokens — fix them and re-run')

    # 6b. Detect other hardcoded "v<old>"-style FILENAMES in source (distinct
    # from the text-content check above): a literal string like
    # "retirement_system_v10.db" or "tax_law_v10.json" baked into a path
    # constant. This script does not rename such files automatically -- they
    # may be live user data (a real SQLite database with 20+ dated backup
    # copies already on disk, in this codebase's case) or an intentionally
    # separate data-schema version that happens to share a number with the
    # app version by coincidence, not by design. Renaming either kind
    # unattended risks orphaning real files or silently collapsing two
    # different version concepts into one. Report-only, so a human decides.
    stale_filename_hits = detect_hardcoded_version_filenames(old_version)
    if stale_filename_hits:
        by_file: dict[Path, list[int]] = {}
        for path, lineno, _line in stale_filename_hits:
            by_file.setdefault(path, []).append(lineno)
        print(
            f'\nNOTE: found {len(stale_filename_hits)} hardcoded "v{old_version}"-style filename/'
            f'identifier reference(s) across {len(by_file)} file(s) (grouped below; tests/ hits '
            f'are expected in bulk if a production file constant is exercised by many test cases '
            f'-- that volume is itself useful signal for how disruptive renaming it would be):'
        )
        for path, linenos in sorted(by_file.items()):
            nums = ', '.join(str(n) for n in linenos)
            print(f'  {path.relative_to(ROOT)}: line(s) {nums}')
        print(
            '  These are NOT renamed automatically. If the number is meant to track the app\n'
            '  version, consider renaming the file to drop the version suffix entirely (e.g.\n'
            '  "retirement_system.db" instead of "retirement_system_v10.db") so it never goes\n'
            '  stale again -- then update every reference above, plus any file(s) already on\n'
            '  disk under the old name (with a read-fallback to the old name if the file may\n'
            '  hold live user data). If the number is an independent data-schema version\n'
            '  (not the app version), leave it alone; it is a coincidence, not a bug.'
        )

    print(f'\nDone. Version is now {new_version}.')
    print('Next steps:')
    print('  • If the results model schema changed, regenerate the contract fixture:')
    print('      python -m pytest tests/test_detailed_results_ui_functional.py -k contract -s')
    print('  • Commit all changed files.')
    return old_version


# --------------------------------------------------------------------------
# Step 6.1 -- reference sweep
# --------------------------------------------------------------------------

def sweep_folder_references(
    old_name: str,
    new_name: str,
    *,
    roots: list[Path] | None = None,
    include_history: bool = False,
    apply: bool = False,
) -> dict[Path, list[tuple[int, str, str]]]:
    """Rewrite every literal occurrence of ``old_name`` to ``new_name`` across the
    allowlisted roots. Returns ``{path: [(line_no, old_line, new_line), ...]}``
    for every file that changed (or would change, if ``apply`` is False).

    Plain substring replacement, not regex -- ``old_name`` is a fixed string
    like "Version 12", and a substring match against "Version 12 - ChatpGPT"
    naturally leaves the " - ChatpGPT" suffix untouched without any special
    casing (the suffix is simply outside the matched span). This also means
    the deliberate "ChatpGPT" typo in that suffix is preserved verbatim,
    exactly as the ticket requires -- correcting it is a different ticket.

    Skips the same binary suffixes check_version_surfaces.py does, and any
    file that fails to decode as UTF-8 (never crash a sweep on a stray binary
    the suffix list didn't anticipate).
    """
    swept_roots = list(roots) if roots is not None else _default_sweep_roots()
    if include_history:
        swept_roots += HISTORY_ROOTS

    report: dict[Path, list[tuple[int, str, str]]] = {}
    for base in swept_roots:
        if not base.exists():
            continue
        for p in _iter_sweep_files(base):
            if p.suffix.lower() in BINARY_SUFFIXES:
                continue
            # The version tools quote old folder paths as historical examples;
            # rewriting them would make those examples false (2026-11-30 trial).
            if p.name in {'bump_version.py', 'check_version_surfaces.py'}:
                continue
            try:
                text = p.read_text(encoding='utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            if old_name not in text:
                continue
            new_text = text.replace(old_name, new_name)
            old_lines = text.splitlines()
            new_lines = new_text.splitlines()
            changed = [
                (i + 1, ol, nl)
                for i, (ol, nl) in enumerate(zip(old_lines, new_lines))
                if ol != nl
            ]
            report[p] = changed
            if apply:
                p.write_text(new_text, encoding='utf-8')
    return report


def print_sweep_report(report: dict[Path, list[tuple[int, str, str]]], applied: bool) -> None:
    if not report:
        print('No references found -- nothing to change.')
        return
    verb = 'Changed' if applied else 'Would change'
    for path, changes in sorted(report.items()):
        rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
        print(f'{verb} {rel} ({len(changes)} line(s)):')
        for line_no, old_line, new_line in changes:
            print(f'    {line_no}: {old_line.strip()!r} -> {new_line.strip()!r}')
    if not applied:
        print(f'\n{len(report)} file(s) would change. Re-run with --apply to write them.')
    else:
        print(f'\n{len(report)} file(s) updated.')


# --------------------------------------------------------------------------
# Step 6.2 -- preflight
# --------------------------------------------------------------------------

def _default_git_status_dirty(root: Path) -> bool:
    r = subprocess.run(
        ['git', 'status', '--porcelain'], cwd=root, text=True, capture_output=True,
    )
    return bool(r.stdout.strip())


def _build_process_query(root: Path, own_pid: int) -> str:
    """PowerShell query for processes whose executable or command line path into
    ``root``. Excludes the query's own powershell.exe ($PID) and this Python
    process: both carry ``root`` in their command line, and before 2026-11-30
    the query matched itself and blocked every rename."""
    root_str = str(root)
    return (
        'Get-CimInstance Win32_Process | '
        f'Where-Object {{ $_.ProcessId -ne $PID -and $_.ProcessId -ne {own_pid} -and ('
        f'($_.ExecutablePath -and $_.ExecutablePath -like "{root_str}*") -or '
        f'($_.CommandLine -and $_.CommandLine -like "*{root_str}*")) }} | '
        'ForEach-Object { "$($_.ProcessId):$($_.Name)" }'
    )


def _default_list_blocking_processes(root: Path) -> list[str]:
    """Processes whose executable or command line path into ``root``. Uses
    PowerShell's CIM process table rather than plain tasklist, since only CIM
    exposes CommandLine/ExecutablePath for matching a path substring."""
    ps = _build_process_query(root, os.getpid())
    r = subprocess.run(
        ['powershell', '-NoProfile', '-Command', ps],
        text=True, capture_output=True,
    )
    if r.returncode != 0:
        # Can't determine -- fail open on the side of NOT blocking a rename
        # over a PowerShell error; the rename script's own retry loop and
        # Move-Item failure message are the real backstop.
        return []
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]


def _default_db_handle_open(root: Path) -> bool:
    """Best-effort probe: on Windows, renaming a file to itself fails with
    PermissionError if another process holds an incompatible handle on it.
    Not airtight (a handle opened with FILE_SHARE_DELETE would not trip this),
    but catches the common case -- the app or a stray script has the DB open --
    which is exactly what this preflight exists to warn about."""
    db = root / 'local_state' / 'retirement_system_v10.db'
    if not db.exists():
        return False
    try:
        os.rename(db, db)
        return False
    except OSError:
        return True


def preflight_folder_rename(
    root: Path,
    new_path: Path,
    *,
    git_status_dirty_fn=None,
    process_lister_fn=None,
    db_handle_probe_fn=None,
) -> list[str]:
    """Returns a list of human-readable blocker messages; empty means clear to
    proceed. Every check is behind an injectable function so this can be unit-
    tested with fakes instead of touching real git/PowerShell/the filesystem's
    lock state -- see tests/test_bump_version_folder_rename.py."""
    git_status_dirty_fn = git_status_dirty_fn or _default_git_status_dirty
    process_lister_fn = process_lister_fn or _default_list_blocking_processes
    db_handle_probe_fn = db_handle_probe_fn or _default_db_handle_open

    blockers: list[str] = []

    if git_status_dirty_fn(root):
        blockers.append(
            'The git tree is dirty. Commit or stash before renaming -- a rename '
            'mid-edit makes it hard to tell what changed from where.'
        )

    if new_path.exists():
        blockers.append(f'Target folder already exists: {new_path}')

    procs = process_lister_fn(root)
    if procs:
        names = ', '.join(procs)
        blockers.append(
            f'Process(es) running out of this tree: {names}. Close them first -- a VS '
            'Code window with this folder open, a terminal cd\'d here, or the running '
            'app itself are the most likely culprits and will otherwise turn a rename '
            'into a confusing partial failure.'
        )

    if db_handle_probe_fn(root):
        blockers.append(
            'local_state/retirement_system_v10.db appears to have an open handle. '
            'Close the running app (or whatever else has the plan open) first.'
        )

    return blockers


# --------------------------------------------------------------------------
# Step 6.3 -- out-of-process rename
# --------------------------------------------------------------------------

def _build_rename_script(
    pid: int, root: Path, new_path: Path, *, pause: bool = False,
    retries: int = 1, retry_seconds: int = 2, repoint_jobs: bool = False,
) -> str:
    """Pure string-builder, unit-testable without launching anything. The
    script waits for the parent PID to exit (bounded ~30s, so a hung parent
    can't wedge it forever), moves the folder, and self-deletes either way.

    On failure it deliberately does NOT try to roll back a folder-reference
    sweep that already ran -- that sweep is a normal commit, and telling the
    user to `git checkout --` it is more reliable than a half-written undo
    path racing against whatever caused Move-Item to fail in the first place.

    ``pause`` is for the launched helper, which owns its console window: it
    waits for Enter after a failure and closes 15 s after a success, so the
    result can be read. The synchronous tests build it without the pause.

    ``retries``: Windows Search and Defender hold a file for a moment, and one
    open file makes a directory move fail, so the launched helper tries
    several times (2026-12-01). ``repoint_jobs``: after a successful move, run
    tools/launchers/repoint_scheduled_tasks.ps1 -Apply from the new folder, so
    Windows scheduled tasks and Claude scheduled jobs follow the rename.
    """
    repoint = (
        '    $repoint = Join-Path $newPath "tools\\launchers\\repoint_scheduled_tasks.ps1"\n'
        '    if (Test-Path -LiteralPath $repoint) {\n'
        '        Write-Host ""\n'
        '        & $repoint -Old $root -New $newPath -Apply\n'
        '    }\n'
    ) if repoint_jobs else ''
    tail = (
        'if ($renamed) { Write-Host "This window closes in 15 seconds."; Start-Sleep -Seconds 15 }\n'
        'else { Read-Host "Press Enter to close" | Out-Null }\n'
    ) if pause else ''
    return (
        '$ErrorActionPreference = "Stop"\n'
        f'$parentPid = {pid}\n'
        f'$root = "{root}"\n'
        f'$newPath = "{new_path}"\n'
        '$deadline = (Get-Date).AddSeconds(30)\n'
        'while ((Get-Date) -lt $deadline) {\n'
        '    $p = Get-Process -Id $parentPid -ErrorAction SilentlyContinue\n'
        '    if (-not $p) { break }\n'
        '    Start-Sleep -Milliseconds 250\n'
        '}\n'
        '$renamed = $false\n'
        'try {\n'
        f'    for ($attempt = 1; $attempt -le {retries}; $attempt++) {{\n'
        # [IO.Directory]::Move is one atomic rename. Move-Item was replaced
        # (2026-12-01): when blocked it left an empty target folder behind,
        # so every retry then failed with "file already exists".
        '        try { [System.IO.Directory]::Move($root, $newPath); break }\n'
        '        catch {\n'
        f'            if ($attempt -ge {retries}) {{ throw }}\n'
        f'            Write-Host "Folder busy (attempt $attempt of {retries}), retrying..."\n'
        f'            Start-Sleep -Seconds {retry_seconds}\n'
        '        }\n'
        '    }\n'
        '    $renamed = $true\n'
        '    Write-Host "Renamed to: $newPath"\n'
        '    Write-Host "The old desktop shortcut holds an absolute path into the folder '
        'that no longer exists there -- re-run tools\\INSTALL_DESKTOP_ICON.py from the new '
        'location to refresh it."\n'
        '    Write-Host "Relaunch with: $newPath\\launchers\\START_APP.bat"\n'
        + repoint +
        '} catch {\n'
        '    Write-Host "Rename FAILED: $_"\n'
        '    Write-Host "Something still has the folder open. Close every program using it as its '
        'working directory or holding a file in it (a Claude Code session, terminal, editor, '
        'File Explorer window inside it, or the running app), then run the command again."\n'
        '    Write-Host "Nothing was moved. If a reference sweep already ran and was '
        'committed, that commit is untouched -- `git checkout --` in the original '
        'location reverts it if you want to undo the whole attempt."\n'
        '}\n'
        'Remove-Item -Path $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\n'
        + tail
    )


# CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP. Not DETACHED_PROCESS: on
# 2026-11-30 a detached PowerShell never ran on the owner's machine (from a
# normal terminal too), so the rename silently did nothing. A new console runs
# and is the window the user is told to watch.
HELPER_CREATIONFLAGS = 0x00000010 | 0x00000200

# The launched helper tries the move this many times, this many seconds apart.
RENAME_RETRIES = 10
RENAME_RETRY_SECONDS = 2

REPOINT_SCRIPT = Path('tools') / 'launchers' / 'repoint_scheduled_tasks.ps1'

# Only a folder named like this is renamed by --rename-folder. Any other checkout
# name (e.g. 'Retirement Planner') is left alone.
WORKSPACE_FOLDER_PATTERN = re.compile(r'Version \d+')


def scheduled_jobs_dry_run(root: Path, new_path: Path) -> str:
    """What the rename helper will re-point afterwards: repoint_scheduled_tasks.ps1's dry run."""
    script = root / REPOINT_SCRIPT
    if sys.platform != 'win32' or not script.exists():
        return ''
    r = subprocess.run(
        ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script),
         '-Old', str(root), '-New', str(new_path)],
        text=True, capture_output=True, cwd=str(Path(tempfile.gettempdir())),
    )
    return (r.stdout + r.stderr).strip()


def rename_folder_out_of_process(root: Path, new_path: Path) -> None:
    """Launch a PowerShell helper in its own window that waits for this process to exit,
    then moves ``root`` to ``new_path``, and exit immediately.

    Why out-of-process at all: on Windows a process cannot rename a directory
    that is its own current working directory, or that holds any open file
    handle underneath it (and this interpreter's own module-loading machinery,
    plus anything this script imported from ROOT, can pin such a handle). The
    only reliable way to release every handle this process holds on ``root``
    is for the process to actually exit -- so the rename has to happen in a
    process that outlives this one, and this one has to get out of the way.
    """
    script = _build_rename_script(
        os.getpid(), root, new_path, pause=True, repoint_jobs=True,
        retries=RENAME_RETRIES, retry_seconds=RENAME_RETRY_SECONDS,
    )
    script_path = Path(tempfile.gettempdir()) / f'bump_version_rename_{os.getpid()}.ps1'
    script_path.write_text(script, encoding='utf-8')

    subprocess.Popen(
        ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script_path)],
        creationflags=HELPER_CREATIONFLAGS,
        cwd=str(Path(tempfile.gettempdir())),  # not root -- avoid pinning a handle on it
    )
    print(f'Launched rename helper in a new window: {script_path}')
    print(f'This process is exiting now so its handle on {root} is released.')
    print(f'Watch for the PowerShell window/output to confirm the move to {new_path}.')
    sys.exit(0)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('new_version')
    parser.add_argument(
        '--folder-name', default=None,
        help='New workspace folder name. Default: "Version <new_version>".',
    )
    parser.add_argument(
        '--sweep-folder-refs', action='store_true',
        help='Also rewrite "Version <old>" text references (see module docstring for scope).',
    )
    parser.add_argument(
        '--include-history', action='store_true',
        help='Also sweep documentation/archive (covers reports/ and superpowers/plans/ within it).',
    )
    parser.add_argument(
        '--apply', action='store_true',
        help='Write the folder-reference sweep. Without this, --sweep-folder-refs only reports.',
    )
    parser.add_argument(
        '--rename-folder', action='store_true',
        help='Run preflight checks and rename the workspace folder out-of-process. Requires --apply.',
    )
    return parser


def main(argv: list[str]) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    old_version = bump(args.new_version)

    wants_folder_work = args.sweep_folder_refs or args.rename_folder
    if not wants_folder_work:
        return 0

    new_name = args.folder_name or f'Version {args.new_version}'

    # The sweep needs the old version to know what text to rewrite; the rename
    # does not (it moves ROOT itself), so the documented "commit, then re-run
    # with just --rename-folder --apply" step works once the bump is in place.
    if old_version is None and args.sweep_folder_refs:
        fail(
            'Already at this version, so there is no "Version <old>" to sweep '
            'from. Re-run without --sweep-folder-refs, or bump to a new '
            'version number first.'
        )

    if args.sweep_folder_refs:
        old_name = f'Version {old_version}'
        print(f'\nSweeping folder references: {old_name!r} -> {new_name!r}')
        report = sweep_folder_references(
            old_name, new_name, include_history=args.include_history, apply=args.apply,
        )
        print_sweep_report(report, applied=args.apply)

    if args.rename_folder:
        if not args.apply:
            fail('--rename-folder requires --apply -- this is the step that actually moves the folder.')
        new_path = ROOT.parent / new_name
        if ROOT.name == new_name:
            print(f'\nThe workspace folder is already named {new_name!r}. Nothing to rename.')
            return 0
        if not WORKSPACE_FOLDER_PATTERN.fullmatch(ROOT.name):
            # Checkout has another name (e.g. 'Retirement Planner'): leave it alone and
            # do not launch the helper, so scheduled tasks are not re-pointed.
            print(f'\nThe workspace folder is {ROOT.name!r}, not "Version <number>". '
                  'Nothing to rename; scheduled tasks were not re-pointed.')
            return 0
        print(f'\nPreflight for renaming {ROOT} -> {new_path}')
        blockers = preflight_folder_rename(ROOT, new_path)
        if blockers:
            print('Refusing to rename -- blocked by:', file=sys.stderr)
            for b in blockers:
                print(f'  - {b}', file=sys.stderr)
            return 1
        jobs = scheduled_jobs_dry_run(ROOT, new_path)
        if jobs:
            print('\nAfter the move, the helper re-points these scheduled jobs:')
            print(jobs)
        print('Preflight clear. Launching the rename helper...')
        print('Preflight cannot see a process whose working directory is the folder (a Claude Code\n'
              'session, a terminal cd\'d into it). If the helper window reports a failure, close those.')
        rename_folder_out_of_process(ROOT, new_path)  # exits the process on success

    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
