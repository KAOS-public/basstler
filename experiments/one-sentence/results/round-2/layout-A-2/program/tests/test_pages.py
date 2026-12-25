import subprocess
import sys
from pathlib import Path

import pytest

from pages import paginate

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*arguments, text=""):
    return subprocess.run(
        [sys.executable, str(MAIN), "render", *arguments],
        input=text, capture_output=True, text=True,
    )


def numbered(count):
    return [f"line {number}" for number in range(count)]


def foot(number, width=20):
    return ["", " " * ((width - len(f"- {number} -")) // 2) + f"- {number} -"]


def test_pages_follow_each_other_and_the_last_is_filled_up():
    lines = numbered(11)
    assert paginate(lines, 10, 20) == [
        *lines[:8], *foot(1), *lines[8:], *[""] * 5, *foot(2)]


def test_full_last_page_gets_no_filling():
    lines = numbered(16)
    assert paginate(lines, 10, 20) == [
        *lines[:8], *foot(1), *lines[8:], *foot(2)]


@pytest.mark.parametrize("width, indent", [(20, 7), (21, 8), (60, 27)])
def test_page_number_is_centred_with_the_smaller_half_left(width, indent):
    assert paginate(["a"], 10, width)[-1] == " " * indent + "- 1 -"


def test_longer_page_number_is_centred_too():
    assert paginate(numbered(80), 10, 20)[-1] == " " * 7 + "- 10 -"


def test_empty_lines_that_would_start_a_page_are_left_out():
    first, second = numbered(8), ["x", "", "y"]
    lines = ["", "", *first, "", "", "", *second]
    assert paginate(lines, 10, 20) == [
        *first, *foot(1), *second, *[""] * 5, *foot(2)]


def test_empty_lines_inside_and_at_the_end_of_a_page_stay():
    lines = ["a", "", "", "b", ""]
    assert paginate(lines, 10, 20) == [*lines, *[""] * 3, *foot(1)]


def test_only_empty_lines_left_start_no_page():
    lines = numbered(8)
    assert paginate([*lines, *[""] * 20], 10, 20) == [*lines, *foot(1)]


@pytest.mark.parametrize("lines", [[], [""], [""] * 30])
def test_nothing_to_print_gives_no_page(lines):
    assert paginate(lines, 10, 20) == []


@pytest.mark.parametrize("text", [
    "", "\n\n", ".verbatim\n\n\n.end\n", ".set a b\n",
])
def test_command_prints_nothing_without_words(text):
    result = run("--page", "10", text=text)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("length", [10, 200])
def test_page_option_sets_the_length(length):
    result = run("--page", str(length), "--width", "20", text="a")
    assert result.returncode == 0
    assert result.stdout.split("\n") == [
        "a", *[""] * (length - 3), *foot(1), ""]


def test_page_number_is_centred_in_the_default_width():
    result = run("--page", "10", text="a")
    assert result.stdout.splitlines()[-1] == " " * 27 + "- 1 -"


def test_output_is_unchanged_without_the_option():
    assert run(text="a\n\nb").stdout == "a\n\nb\n"


def test_text_error_prints_no_page():
    result = run("--page", "10", text="a\n\n.nothing")
    assert (result.returncode, result.stdout) == (
        1, "line 3: unknown directive: .nothing\n")


@pytest.mark.parametrize("value", ["9", "201", "010", "x"])
def test_bad_page_value(value):
    result = run("--page", value)
    assert (result.returncode, result.stdout) == (
        2, f"error: bad value: --page: {value}\n")


def test_missing_page_value():
    assert run("--page").stdout == "error: missing value: --page\n"
