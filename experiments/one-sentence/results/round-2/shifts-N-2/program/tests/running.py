"""Running the program as its users do."""

import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run_command(text, arguments):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode() if isinstance(text, str) else text,
        capture_output=True,
    )


def assert_output(result, lines):
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode().splitlines() == list(lines)


def assert_fault(result, code, fault):
    assert result.returncode == code
    assert result.stdout == b""
    assert result.stderr == b"error: " + fault + b"\n"
