import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *arguments):
    return subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text,
        capture_output=True,
        text=True,
        timeout=30,
    )


def assert_output(text, expected, *arguments):
    result = run(text, *arguments)

    assert (result.returncode, result.stdout, result.stderr) == (0, expected, "")


def assert_plan(text, expected, *options):
    assert_output(text, expected, "plan", *options)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("paint 20 build\nbuild 30\n", "0 30 build\n30 50 paint\n"),
        ("", ""),
        ("\n   \n\n", ""),
        ("\n  a   5  \n\n   b 00007   a   \n", "0 5 a\n5 12 b\n"),
        ("b 1\na 2\n", "0 2 a\n2 3 b\n"),
        ("c 1 a\na 2\nb 3\n", "0 2 a\n2 5 b\n5 6 c\n"),
        ("c 1 a b\na 2\nb 3\n", "0 3 b\n3 5 a\n5 6 c\n"),
        ("b 2 a a\na 1", "0 1 a\n1 3 b\n"),
        ("A-_9 99999\n9abcdefghijklmnopqrs 1 A-_9\n",
         "0 99999 A-_9\n99999 100000 9abcdefghijklmnopqrs\n"),
    ],
)
def test_plan(text, expected):
    assert_plan(text, expected)


def test_long_chain_written_backwards():
    count = 5000
    lines = [f"j{i} 1 j{i + 1}" for i in range(count - 1)]
    lines.append(f"j{count - 1} 1")

    result = run("\n".join(lines), "plan")

    printed = result.stdout.splitlines()
    assert result.returncode == 0
    assert len(printed) == count
    assert printed[0] == f"0 1 j{count - 1}"
    assert printed[-1] == f"{count - 1} {count} j0"
