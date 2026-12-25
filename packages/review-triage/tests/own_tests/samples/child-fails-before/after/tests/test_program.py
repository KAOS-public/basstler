from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROGRAM = Path(__file__).parents[1] / "program.py"


def test_no_argument_prints_nothing():
    ended = subprocess.run(
        [sys.executable, PROGRAM], capture_output=True, encoding="utf-8"
    )
    assert ended.stdout == "nothing\n"
