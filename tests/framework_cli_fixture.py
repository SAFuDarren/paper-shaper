"""Run ordinary synthetic CLI combinations through the real parser and dispatch."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys


CLI = Path(__file__).resolve().parents[1] / "scripts" / "framework.py"
sys.path.insert(0, str(CLI.parent))


def run_framework(*args, cwd=None):
    from framework import main

    argv = list(map(str, args))
    stdout, stderr = StringIO(), StringIO()
    original_cwd = os.getcwd() if cwd is not None else None
    try:
        if cwd is not None:
            os.chdir(cwd)
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                code = main(argv)
            except SystemExit as exc:
                code = exc.code
    finally:
        if original_cwd is not None:
            os.chdir(original_cwd)
    return subprocess.CompletedProcess(argv, code, stdout.getvalue(), stderr.getvalue())
