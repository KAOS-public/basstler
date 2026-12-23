import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "main.py"

# Lets tests import the modules of the program.
sys.path.insert(0, str(ROOT))


@pytest.fixture
def send():
    """Sends one command to a running program and returns its answer."""
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as program:

        def send_command(do, **fields):
            program.stdin.write(json.dumps({"do": do, **fields}) + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        yield send_command
        program.stdin.close()
