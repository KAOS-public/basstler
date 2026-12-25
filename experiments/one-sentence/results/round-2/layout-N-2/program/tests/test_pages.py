import pytest

from test_render import assert_error, run


def paged(text, length=10, *arguments):
    result = run(text, "render", "--page", str(length), *arguments)
    assert result.returncode == 0
    return result.stdout


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"])


def foot(number, width=60):
    label = f"- {number} -"
    return ["", " " * ((width - len(label)) // 2) + label]


def page(number, *lines, room=8):
    return [*lines, *[""] * (room - len(lines)), *foot(number)]


def printed(*pages):
    return "".join(line + "\n" for one in pages for line in one)


def numbered(first, last):
    return [f"x{number}" for number in range(first, last + 1)]


@pytest.mark.parametrize("count", [1, 7, 8])
def test_one_page_is_filled_up(count):
    lines = numbered(1, count)
    assert paged(verbatim(*lines)) == printed(page(1, *lines))


def test_pages_follow_each_other_directly():
    assert paged(verbatim(*numbered(1, 17))) == printed(
        page(1, *numbered(1, 8)),
        page(2, *numbered(9, 16)),
        page(3, "x17"),
    )


def test_empty_lines_at_the_start_of_pages_are_left_out():
    lines = ["", "", *numbered(1, 8), "", "", "", "x9"]
    assert paged(verbatim(*lines)) == printed(
        page(1, *numbered(1, 8)), page(2, "x9")
    )


def test_empty_lines_inside_and_at_the_end_of_a_page_are_kept():
    lines = ["x1", "", "", "x2", "", "", "", "", "x3"]
    assert paged(verbatim(*lines)) == printed(
        page(1, "x1", "", "", "x2"), page(2, "x3")
    )


def test_only_empty_lines_left_start_no_page():
    lines = [*numbered(1, 8), *[""] * 20]
    assert paged(verbatim(*lines)) == printed(page(1, *numbered(1, 8)))


@pytest.mark.parametrize("text", ["", "\n\n", verbatim("", "", "")])
def test_output_without_text_prints_nothing(text):
    assert paged(text) == ""


def test_notes_are_on_the_pages():
    text = "a[^n]\n.note n b"
    assert paged(text) == printed(
        page(1, "a[1]", "", "-" * 10, "[1] b")
    )


@pytest.mark.parametrize("width", [20, 21, 200])
def test_number_is_centred_in_the_width(width):
    last = paged("a", 10, "--width", str(width)).splitlines()[-1]
    assert last == foot(1, width)[1]


def test_numbers_of_two_digits():
    output = paged(verbatim(*numbered(1, 80))).splitlines()
    assert len(output) == 100
    assert output[-1] == " " * 27 + "- 10 -"


def test_longest_page():
    assert paged("a", 200) == printed(page(1, "a", room=198))


@pytest.mark.parametrize("value", ["9", "201", "010", "x"])
def test_bad_page(value):
    assert_error(
        ("render", "--page", value), f"error: bad value: --page: {value}"
    )


def test_page_given_twice():
    assert_error(
        ("render", "--page", "10", "--page", "10"),
        "error: option given twice: --page",
    )
