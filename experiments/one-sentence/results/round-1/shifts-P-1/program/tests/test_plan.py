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


def assert_plan(text, *lines, options=()):
    assert_prints(run(text, "plan", *options), lines)


def assert_prints(result, lines):
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout == "".join(line + "\n" for line in lines)


def test_dependency_on_a_later_line():
    assert_plan("paint 20 build\nbuild 30\n", "0 30 build", "30 50 paint")


@pytest.mark.parametrize("text", ["", "\n", "\n   \n\n"])
def test_text_without_jobs_prints_nothing(text):
    assert_plan(text)


def test_blank_lines_and_extra_spaces_are_ignored():
    assert_plan("\n  a   5  \n   \n b  3   a ", "0 5 a", "5 8 b")


def test_free_jobs_are_done_in_text_order():
    assert_plan("z 2\na 2\nm 2\n", "0 2 z", "2 4 a", "4 6 m")


def test_earlier_line_goes_first_as_soon_as_it_is_ready():
    assert_plan(
        "late 1 first\nfirst 2\nother 1\n",
        "0 2 first",
        "2 3 late",
        "3 4 other",
    )


def test_job_waits_for_all_its_dependencies():
    assert_plan("c 1 a b\na 2\nb 3\n", "0 3 b", "3 5 a", "5 6 c")


def test_naming_a_dependency_twice_changes_nothing():
    assert_plan("b 1 a a\na 2\n", "0 2 a", "2 3 b")


def test_limits_of_names_and_lengths():
    longest = "A" * 20
    assert_plan(
        f"{longest} 99999\n9-_z 00001 {longest}\n",
        f"0 99999 {longest}",
        "99999 100000 9-_z",
    )


def test_long_chain_written_backwards():
    count = 3000
    lines = [f"j{i} 1 j{i + 1}" for i in range(count - 1)]
    lines.append(f"j{count - 1} 1")
    expected = [f"{n} {n + 1} j{count - 1 - n}" for n in range(count)]
    assert_plan("\n".join(lines), *expected)
