from __future__ import annotations

import subprocess
import sys


def test_child_prints_the_value():
    ended = subprocess.run(
        [sys.executable, "-c", "import program; print(program.VALUE)"],
        capture_output=True,
        encoding="utf-8",
    )
    assert ended.stdout == "young\n"
