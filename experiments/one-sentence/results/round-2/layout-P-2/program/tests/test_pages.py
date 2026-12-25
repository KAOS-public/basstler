import pytest

from render import render
from test_render import run


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"])


def numbered(first, last):
    return [f"line {number}" for number in range(first, last + 1)]


def footer(number, width=60):
    left = (width - len(f"- {number} -")) // 2
    return ["", " " * left + f"- {number} -"]


def printed(*lines):
    return "".join(line + "\n" for line in lines)


def pages_of(text, page=10, width=60):
    return render(text, width, page).split("\n")[:-1]


def test_one_short_page_is_filled_up():
    assert pages_of("a") == ["a", *[""] * 7, *footer(1)]


def test_full_page_needs_no_filling():
    lines = numbered(1, 8)
    assert pages_of(verbatim(*lines)) == [*lines, *footer(1)]


def test_pages_follow_each_other_directly():
    expected = [
        *numbered(1, 8), *footer(1),
        "line 9", *[""] * 7, *footer(2),
    ]
    assert pages_of(verbatim(*numbered(1, 9))) == expected


def test_empty_lines_are_left_out_at_the_start_of_each_page():
    text = verbatim("", "", *numbered(1, 8), "", "", "", "end")
    expected = [
        *numbered(1, 8), *footer(1),
        "end", *[""] * 7, *footer(2),
    ]
    assert pages_of(text) == expected


def test_empty_lines_inside_and_at_the_end_of_a_page_are_kept():
    text = verbatim("a", "", "", *numbered(1, 3), "", "", "b")
    expected = [
        "a", "", "", *numbered(1, 3), "", "", *footer(1),
        "b", *[""] * 7, *footer(2),
    ]
    assert pages_of(text) == expected


def test_no_page_for_empty_lines_that_are_left():
    text = verbatim(*numbered(1, 8), *[""] * 20)
    assert pages_of(text) == [*numbered(1, 8), *footer(1)]


@pytest.mark.parametrize("text", [
    "", "\n\n", ".set a b", verbatim(), verbatim(*[""] * 30),
    verbatim("  ", "\t"),
])
def test_output_without_filled_lines_prints_nothing(text):
    assert render(text, page=10) == ""


@pytest.mark.parametrize("width", [20, 21, 60])
def test_page_number_is_centred_in_the_width(width):
    assert pages_of("a", width=width)[-2:] == footer(1, width)


def test_page_numbers_with_two_digits():
    lines = numbered(1, 80)
    result = pages_of(verbatim(*lines), width=20)
    assert len(result) == 100
    assert result[9] == " " * 7 + "- 1 -"
    assert result[-1] == " " * 7 + "- 10 -"


def test_longest_page():
    assert pages_of("a", page=200) == ["a", *[""] * 197, *footer(1)]


def test_notes_are_part_of_the_pages():
    result = pages_of("a[^n]\n.note n text")
    assert result[:4] == ["a[1]", "", "-" * 10, "[1] text"]
    assert result[-2:] == footer(1)


def test_other_line_break_characters_do_not_count_as_lines():
    result = render(verbatim("a\u2028b\rc"), page=10)
    assert result == printed("a\u2028b\rc", *[""] * 7, *footer(1))


def test_without_page_nothing_changes():
    assert render(verbatim("", "a", "")) == "\na\n\n"


def test_page_option():
    result = run(["render", "--page", "10", "--width", "20"], "a")
    assert result.returncode == 0
    assert result.stdout.decode() == render("a", 20, 10)


def test_text_error_prints_no_page():
    result = run(["render", "--page", "10"], "a\n.end")
    assert result.returncode == 1
    assert result.stdout == b"line 2: nothing to end\n"


@pytest.mark.parametrize("value", ["9", "201", "0", "010", "x", "-10"])
def test_bad_page(value):
    result = run(["render", "--page", value], "a")
    expected = f"error: bad value: --page: {value}\n".encode()
    assert (result.returncode, result.stdout) == (2, expected)


@pytest.mark.parametrize("arguments, message", [
    (["--page"], "missing value: --page"),
    (["--page", "10", "--page", "10"], "option given twice: --page"),
])
def test_wrong_page_arguments(arguments, message):
    result = run(["render", *arguments], "a")
    assert result.stdout == f"error: {message}\n".encode()
