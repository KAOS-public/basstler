import pytest
from test_render import assert_error, render


def paged(text, *options):
    return render(text, "--page", "10", *options).split("\n")[:-1]


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"]) + "\n"


def foot(number, width=60):
    return ["", " " * ((width - len(f"- {number} -")) // 2) + f"- {number} -"]


def numbered(first, last):
    return [f"line {number}" for number in range(first, last + 1)]


def test_without_the_option_nothing_changes():
    lines = ["", *numbered(1, 20), ""]
    assert render(verbatim(*lines)).split("\n")[:-1] == lines


def test_short_output_is_filled_up_to_the_page_length():
    assert paged("one\n") == ["one", *[""] * 7, *foot(1)]


@pytest.mark.parametrize("count", [8, 16])
def test_full_pages_get_no_filling(count):
    printed = paged(verbatim(*numbered(1, count)))
    assert len(printed) == count // 8 * 10
    assert printed[:10] == [*numbered(1, 8), *foot(1)]


def test_pages_follow_each_other_and_the_last_is_filled():
    assert paged(verbatim(*numbered(1, 9))) == [
        *numbered(1, 8), *foot(1), "line 9", *[""] * 7, *foot(2)
    ]


def test_empty_lines_do_not_start_a_page():
    lines = ["", "", *numbered(1, 8), "", "", "", "line 9"]
    assert paged(verbatim(*lines)) == [
        *numbered(1, 8), *foot(1), "line 9", *[""] * 7, *foot(2)
    ]


def test_empty_lines_at_the_end_of_a_page_stay():
    lines = [*numbered(1, 7), "", "line 9"]
    assert paged(verbatim(*lines)) == [
        *numbered(1, 7), "", *foot(1), "line 9", *[""] * 7, *foot(2)
    ]


def test_empty_lines_left_over_start_no_page():
    lines = [*numbered(1, 8), *[""] * 20]
    assert paged(verbatim(*lines)) == [*numbered(1, 8), *foot(1)]


@pytest.mark.parametrize(
    "text", ["", "\n\n", ".set a b\n", verbatim(), verbatim(*[""] * 30)]
)
def test_nothing_but_empty_lines_prints_nothing(text):
    assert render(text, "--page", "10") == ""


# "- 1 -" is 5 long: the free space is even for 21 and odd for 20.
@pytest.mark.parametrize("width, spaces", [(20, 7), (21, 8), (60, 27)])
def test_number_is_centred(width, spaces):
    printed = paged("one\n", "--width", str(width))
    assert printed[-1] == " " * spaces + "- 1 -"


def test_numbers_of_two_digits():
    printed = paged(verbatim(*numbered(1, 80)))
    assert printed[-10:] == [*numbered(73, 80), *foot(10)]


def test_longest_page():
    printed = render("one\n", "--page", "200").split("\n")[:-1]
    assert printed == ["one", *[""] * 197, *foot(1)]


@pytest.mark.parametrize("value", ["9", "201", "0", "010", "+10", "x"])
def test_bad_page(value):
    assert_error(("render", "--page", value), f"error: bad value: --page: {value}")


@pytest.mark.parametrize(
    "options, message",
    [
        (["--page"], "missing value: --page"),
        (["--page", "10", "--page"], "option given twice: --page"),
    ],
)
def test_wrong_use_of_the_option(options, message):
    assert_error(("render", *options), f"error: {message}")
