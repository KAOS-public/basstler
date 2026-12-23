import pytest

from render import render
from test_main import run


def pages(text, page=10, width=20):
    """Return the printed lines of the text cut into pages."""
    return render(text, width=width, page=page).splitlines()


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"])


def numbered(first, last):
    return [str(number) for number in range(first, last + 1)]


def foot(number):
    return ["", f"       - {number} -"]


def test_fills_the_last_page_with_empty_lines():
    assert pages("a") == ["a", *[""] * 7, *foot(1)]


def test_pages_follow_each_other_directly():
    text = verbatim(*numbered(1, 10))
    assert pages(text) == [
        *numbered(1, 8), *foot(1), "9", "10", *[""] * 6, *foot(2)]


def test_full_page_starts_no_further_one():
    text = verbatim(*numbered(1, 8), "", "")
    assert pages(text) == [*numbered(1, 8), *foot(1)]


def test_leaves_out_empty_lines_at_the_start_of_each_page():
    text = verbatim("", "", *numbered(1, 8), "", "", "9")
    assert pages(text) == [
        *numbered(1, 8), *foot(1), "9", *[""] * 7, *foot(2)]


def test_keeps_empty_lines_inside_a_page():
    assert pages("a\n\nb")[:3] == ["a", "", "b"]


@pytest.mark.parametrize("text", ["", "\n\n", verbatim("", "")])
def test_prints_nothing_without_lines_to_show(text):
    assert render(text, page=10) == ""


@pytest.mark.parametrize("width, indent", [(20, 7), (21, 8), (60, 27)])
def test_centres_the_page_number(width, indent):
    assert pages("a", width=width)[-1] == " " * indent + "- 1 -"


def test_centres_a_longer_page_number():
    text = verbatim(*numbered(1, 73))
    assert pages(text)[-1] == " " * 7 + "- 10 -"


def test_page_option_cuts_the_output():
    result = run("render", "--page", "12", "--width", "20", text="a")
    assert result.returncode == 0
    assert result.stdout.splitlines() == ["a", *[""] * 9, *foot(1)]


@pytest.mark.parametrize("value", ["9", "201"])
def test_page_option_rejects_values_out_of_range(value):
    result = run("render", "--page", value)
    assert (result.returncode, result.stdout) == (
        2, f"error: bad value: --page: {value}\n")


@pytest.mark.parametrize("value", ["10", "200"])
def test_page_option_accepts_its_limits(value):
    result = run("render", "--page", value, text="a")
    assert len(result.stdout.splitlines()) == int(value)


def test_error_in_the_text_prints_no_page():
    result = run("render", "--page", "10", text="a\n.foo")
    assert (result.returncode, result.stdout) == (
        1, "line 2: unknown directive: .foo\n")
