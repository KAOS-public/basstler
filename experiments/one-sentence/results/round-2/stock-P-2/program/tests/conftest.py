"""Lets the tests import the modules of the program, and run the program."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "main.py"

sys.path.insert(0, str(ROOT))


@pytest.fixture
def ask():
    """Send one request to a running program and wait for its answer."""
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as process:

        def send(request):
            # A string is a request already written as JSON.
            if not isinstance(request, str):
                request = json.dumps(request, ensure_ascii=False)
            process.stdin.write(request + "\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())

        yield send
        process.stdin.close()
    assert process.returncode == 0
