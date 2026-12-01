"""One word per idea in the planner's user-facing text (system review 2026-11-28, W2-08 step 1).

"Build" is the verb, "Results" the place, "Scenario" a what-if version of the plan and "plan" the saved
data. ``tools/check_ui_vocabulary.py`` holds the retired words; this test fails when one comes back.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import check_ui_vocabulary as vocabulary  # noqa: E402


def test_no_retired_words_in_user_facing_text():
    hits = vocabulary.scan()
    assert hits == [], "Retired words in user-facing text (word -> use instead):\n" + "\n".join(hits)


def test_the_lint_reads_visible_text_not_markup():
    assert vocabulary.find_retired_words("Click Build Reports first.") == ["Build Reports"]
    assert vocabulary.find_retired_words("Save Changes, then rebuild.") == ["Rebuild"]
    assert vocabulary.find_retired_words("Saved in Plan Data.") == ["Plan Data"]
    assert vocabulary.find_retired_words("Name this planning case:") == ["planning case"]
    # Action names and attributes inside tags are code, not prose.
    assert vocabulary.find_retired_words('<button data-on-click="rebuildIndex()" title="x">Build</button>') == []
    assert vocabulary.find_retired_words('<div class="plan-data-review">Plan Review</div>') == []


def test_the_new_terms_are_in_the_glossary():
    import json
    import subprocess

    script = (
        "globalThis.window = globalThis; const m = await import(process.argv[1]);"
        "process.stdout.write(JSON.stringify(Object.keys(m.GLOSSARY)));"
    )
    registry = (ROOT / "frontend" / "js" / "help_registry.js").resolve().as_uri()
    out = subprocess.run(["node", "--input-type=module", "-e", script, registry],
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout
    terms = set(json.loads(out))
    assert {"Build", "Results", "Scenario", "Plan"} <= terms
    assert "Planning cases" not in terms
