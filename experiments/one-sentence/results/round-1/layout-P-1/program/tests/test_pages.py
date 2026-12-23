import pytest

from helpers import error_of
from pages import paged_lines
from render import render
from test_main import run


def foot(number, width=20):
    label = f"- {number} -"
    return ["", " " * ((width - len(label)) // 2) + label]


def numbered(first, last):
    return [str(number) for number in range(first, last + 1)]


def test_full_pages_follow_each_other_directly():
    assert paged_lines(numbered(1, 16), 10, 20) == [
        *numbered(1, 8), *foot(1), *numbered(9, 16), *foot(2),
    ]


def test_last_page_is_filled_up_before_its_foot():
    assert paged_lines(numbered(1, 9), 10, 20) == [
        *numbered(1, 8), *foot(1), "9", *[""] * 7, *foot(2),
    ]


@pytest.mark.parametrize("empty", [1, 3, 8, 20])
def test_no_page_starts_with_an_empty_line(empty):
    lines = [""] * empty + numbered(1, 8) + [""] * empty + ["9"]
    assert paged_lines(lines, 10, 20) == [
        *numbered(1, 8), *foot(1), "9", *[""] * 7, *foot(2),
    ]


@pytest.mark.parametrize("empty", [1, 8, 20])
def test_empty_lines_at_the_end_start_no_page(empty):
    lines = numbered(1, 8) + [""] * empty
    assert paged_lines(lines, 10, 20) == [*numbered(1, 8), *foot(1)]


def test_empty_lines_inside_a_page_are_kept():
    lines = ["a", "", "", "b"]
    assert paged_lines(lines, 10, 20) == [*lines, *[""] * 4, *foot(1)]


@pytest.mark.parametrize("lines", [[], [""], [""] * 30])
def test_nothing_to_print_gives_no_page(lines):
    assert paged_lines(lines, 10, 20) == []


@pytest.mark.parametrize("width, spaces", [(20, 7), (21, 8), (22, 8)])
def test_number_is_centred_with_the_smaller_half_on_the_left(width, spaces):
    assert paged_lines(["a"], 10, width)[-1] == " " * spaces + "- 1 -"


def test_longer_numbers_are_centred_too():
    paged = paged_lines(["a"] * 80, 10, 20)
    assert paged[-1] == " " * 7 + "- 10 -"
    assert len(paged) == 100


def test_render_pages_the_laid_out_output():
    text = ".verbatim\n\n  \na\n.end\n"
    assert render(text, width=20, page=10) == (
        "a\n" + "\n" * 8 + " " * 7 + "- 1 -\n"
    )


@pytest.mark.parametrize("text", ["", ".verbatim\n\n \t\n.end"])
def test_render_without_filled_lines_prints_nothing(text):
    assert render(text, page=10) == ""


def test_long_verbatim_line_does_not_move_the_number():
    text = ".verbatim\n" + "x" * 30 + "\n.end"
    assert render(text, width=20, page=10).endswith("\n" + foot(1)[1] + "\n")


def test_page_does_not_change_errors():
    assert error_of(".foo") == "line 1: unknown directive: .foo"
    result = run("render", "--page", "10", text=".foo")
    assert (result.returncode, result.stdout) == (
        1, "line 1: unknown directive: .foo\n"
    )


@pytest.mark.parametrize("length", [10, 200])
def test_page_option_sets_the_length_of_the_pages(length):
    result = run("render", "--page", str(length), "--width", "20", text="a")
    assert result.returncode == 0
    assert result.stdout.split("\n") == [
        "a", *[""] * (length - 3), *foot(1), "",
    ]


@pytest.mark.parametrize("arguments, message", [
    (("--page", "9"), "error: bad value: --page: 9"),
    (("--page", "201"), "error: bad value: --page: 201"),
    (("--page", "010"), "error: bad value: --page: 010"),
    (("--page",), "error: missing value: --page"),
    (("--page", "10", "--page", "10"), "error: option given twice: --page"),
])
def test_wrong_page_option_is_reported(arguments, message):
    result = run("render", *arguments)
    assert (result.returncode, result.stdout) == (2, message + "\n")
