"""check reports every wrong line, all other commands only the first."""
import pytest

from test_main import call


def check_lines(text, *messages):
    output = "".join(f"line {message}\n" for message in messages)
    assert call(["check"], text.encode()) == (output.encode(), 1)


def test_every_wrong_line_in_text_order():
    text = "# Soup\n- egg: 0\n\n- salt\nwater\n> Boil."
    check_lines(text, "2: bad amount", "5: unknown line")


@pytest.mark.parametrize("command", ["titles", "show", "names", "buy", "time", "json"])
def test_other_commands_report_the_first_only(command):
    result = call([command], b"# Soup\n- egg: 0\nwater")
    assert result == (b"line 2: bad amount\n", 1)


@pytest.mark.parametrize("title", ["#", "# Soup\n#  SOUP "])
def test_wrong_title_starts_a_recipe(title):
    number = title.count("\n") + 1
    message = "missing text" if title == "#" else "duplicate title"
    before = "# Soup\n- x\n" if number > 1 else ""
    title = title.split("\n")[-1]
    text = f"{before}{title}\nserves: 2\n- salt\nserves: 3"
    start = text.split("\n").index(title) + 1
    check_lines(text, f"{start}: {message}", f"{start + 3}: too late")


def test_wrong_title_has_its_own_keys():
    text = "# A\nserves: 1\n#\nserves: 2\nserves: 3"
    check_lines(text, "3: missing text", "5: given twice")


def test_a_repeated_title_stays_a_duplicate():
    text = "# A\n# a\n# A"
    check_lines(text, "2: duplicate title", "3: duplicate title")


@pytest.mark.parametrize(
    "line, message",
    [
        ("-", "missing text"),
        ("- : 1", "missing name"),
        ("- egg: 0", "bad amount"),
        (">", "missing text"),
    ],
)
def test_wrong_ingredient_or_step_makes_information_too_late(line, message):
    check_lines(f"# A\n{line}\nserves: 2", f"2: {message}", "3: too late")


def test_bad_value_counts_as_given():
    text = "# A\nserves: 0\nserves: 2\nserves: x\ntime: 1 h"
    check_lines(text, "2: bad value", "3: given twice", "4: given twice")


def test_lines_before_the_first_title_leave_no_trace():
    text = "-\n- salt\nserves: 0\n> Boil.\n# A\nserves: 1"
    check_lines(
        text,
        "1: missing text",
        "2: no recipe yet",
        "3: no recipe yet",
        "4: no recipe yet",
    )


def test_unknown_line_is_not_an_ingredient():
    check_lines("# A\nwater\nserves: 2\nx", "2: unknown line", "4: unknown line")


@pytest.mark.parametrize("title", ["A", "Cake"])
def test_only_still_reports_all_wrong_lines(title):
    result = call(["check", "--only", title], b"# A\nx\n# B\n- y: 0")
    assert result == (b"line 2: unknown line\nline 4: bad amount\n", 1)


def test_wrong_call_comes_first():
    result = call(["check", "x"], b"x\ny")
    assert result == (b"usage: too many arguments\n", 2)
