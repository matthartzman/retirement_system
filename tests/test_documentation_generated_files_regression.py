"""Generated documents are current: each generator's --check passes (system review 2026-11-28, W1-06).

FEATURE_CATALOG.md, API_ROUTES.md and DOCUMENTATION_INDEX.md are never hand-edited. When one of these
fails, run the named tool and commit its output with the change that moved the source.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

GENERATORS = [
    "tools/generate_feature_catalog.py",
    "tools/generate_api_routes.py",
    "tools/generate_documentation_index.py",
]


@pytest.mark.parametrize("tool", GENERATORS)
def test_generated_document_is_current(tool):
    proc = subprocess.run([sys.executable, tool, "--check"], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
