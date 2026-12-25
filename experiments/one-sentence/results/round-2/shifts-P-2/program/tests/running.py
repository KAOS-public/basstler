"""Run the program the way a user does."""

import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    """Text may be bytes, and then the output is bytes too."""
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text,
        capture_output=True,
        text=isinstance(text, str),
        timeout=30,
    )


def assert_fault(result, exit_code, message):
    assert result.returncode == exit_code
    assert result.stdout == ""
    assert result.stderr == f"error: {message}\n"


def assert_output(result, *lines):
    assert result.returncode == 0
    assert result.stdout == "".join(f"{line}\n" for line in lines)
    assert result.stderr == ""


def assert_plan(text, *lines):
    assert_output(run(text, "plan"), *lines)
