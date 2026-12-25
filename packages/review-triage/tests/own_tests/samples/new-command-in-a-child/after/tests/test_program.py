from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROGRAM = Path(__file__).parents[1] / "program.py"


def run(*arguments):
    return subprocess.run(
        [sys.executable, PROGRAM, *arguments], capture_output=True, encoding="utf-8"
    )


def test_greeting_succeeds():
    assert run("greet").returncode == 0


def test_greeting_is_printed():
    assert run("greet").stdout == "greet\n"


def test_count_takes_all():
    assert run("count", "--all").stdout == "count\n"


def test_count_is_printed():
    assert run("count").stdout == "count\n"
