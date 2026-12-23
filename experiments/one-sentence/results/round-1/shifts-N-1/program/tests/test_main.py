import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, command="plan"):
    return subprocess.run(
        [sys.executable, str(MAIN), command],
        input=text,
        capture_output=True,
        text=True,
        timeout=10,
    )


@pytest.mark.parametrize(
    "text, output",
    [
        ("paint 20 build\nbuild 30\n", "0 30 build\n30 50 paint\n"),
        ("", ""),
        ("\n  \n", ""),
        (
            "Build 30   # the shell\npaint 20 BUILD#walls\n",
            "0 30 Build\n30 50 paint\n",
        ),
        ("# nothing but a comment\n", ""),
    ],
)
def test_plan_prints_the_schedule(text, output):
    result = run(text)
    assert (result.returncode, result.stdout) == (0, output)


def test_unknown_command_is_refused():
    result = run("", command="nonsense")
    assert result.returncode != 0
    assert result.stdout == ""
