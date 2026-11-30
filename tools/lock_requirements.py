#!/usr/bin/env python3
"""Regenerate the hash-locked requirement files that CI and the release build install.

The human-edited inputs stay as they are (``requirements.txt``, ``requirements-gateway.txt``,
``requirements-dev.txt``, ``requirements-build.txt``). The ``*.lock`` files are generated from
them by pip-tools with ``--generate-hashes`` and installed with ``pip install --require-hashes``:

    requirements.lock        <- requirements.txt                       (e2e job)
    requirements-dev.lock    <- requirements.txt + -gateway + -dev     (fast-gates, test, nightly, audit)
    requirements-build.lock  <- requirements.txt + -build              (build job, release workflow)

The locks target the CI platform: Windows, CPython 3.14. Run this with that interpreter
(``py -3.14``) so environment markers and wheel availability resolve the way CI sees them::

    py -3.14 -m pip install pip-tools
    py -3.14 tools/lock_requirements.py              # re-lock, keeping current pins where allowed
    py -3.14 tools/lock_requirements.py --upgrade    # move every pin to the newest allowed version
    py -3.14 tools/lock_requirements.py --upgrade-package cryptography

Afterwards, prove the locks install (pip --no-cache-dir) and audit clean (see CONTRIBUTING.md,
"Hash-locked requirements").
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LOCKS: dict[str, tuple[str, ...]] = {
    "requirements.lock": ("requirements.txt",),
    "requirements-dev.lock": ("requirements.txt", "requirements-gateway.txt", "requirements-dev.txt"),
    "requirements-build.lock": ("requirements.txt", "requirements-build.txt"),
}

TARGET_PYTHON = (3, 14)


def _pip_compile() -> str:
    # The console script, not ``python -m piptools``: run from the repo root, ``-m`` puts the root on
    # sys.path and the repo's build.py shadows the ``build`` package that pip-tools imports.
    name = "pip-compile.exe" if sys.platform == "win32" else "pip-compile"
    script = Path(sysconfig.get_path("scripts")) / name
    if not script.exists():
        raise SystemExit(f"pip-compile not found at {script}; run: {sys.executable} -m pip install pip-tools")
    return str(script)


def compile_command(output: str, inputs: tuple[str, ...], extra: list[str]) -> list[str]:
    return [
        _pip_compile(),
        "--quiet",
        "--generate-hashes",
        "--allow-unsafe",          # pin setuptools too (PyInstaller needs it); --require-hashes needs every pin
        "--strip-extras",
        "--no-emit-index-url",
        "--output-file", output,
        *extra,
        *inputs,
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--upgrade", action="store_true", help="move every pin to the newest allowed version")
    parser.add_argument("--upgrade-package", action="append", default=[], metavar="NAME",
                        help="move one package to its newest allowed version (repeatable)")
    args = parser.parse_args(argv)

    if sys.version_info[:2] != TARGET_PYTHON or sys.platform != "win32":
        print(f"warning: the locks target Windows / CPython {TARGET_PYTHON[0]}.{TARGET_PYTHON[1]} (CI); "
              f"this is {sys.platform} / {sys.version_info[0]}.{sys.version_info[1]}. "
              "Markers and wheels may resolve differently.", file=sys.stderr)

    extra: list[str] = []
    if args.upgrade:
        extra.append("--upgrade")
    for name in args.upgrade_package:
        extra += ["--upgrade-package", name]

    env = dict(os.environ, CUSTOM_COMPILE_COMMAND="python tools/lock_requirements.py")
    for output, inputs in LOCKS.items():
        print(f"locking {output} <- {' + '.join(inputs)}")
        rc = subprocess.run(compile_command(output, inputs, extra), cwd=ROOT, env=env).returncode
        if rc != 0:
            print(f"pip-compile failed for {output} (exit {rc})", file=sys.stderr)
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
