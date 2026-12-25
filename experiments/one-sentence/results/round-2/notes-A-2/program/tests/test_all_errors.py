"""check reports every wrong line; all other commands only the first one."""

import pytest
from test_main import COMMANDS, assert_output


def assert_wrong_lines(text, *errors):
    assert_output("check", text, "".join(f"{each}\n" for each in errors), 1)


def test_every_wrong_line_in_text_order():
    text = "# Soup\n- egg: 0\n\n- salt\nbad\n>\n"
    assert_wrong_lines(
        text, "line 2: bad amount", "line 5: unknown line", "line 6: missing text"
    )


@pytest.mark.parametrize("command", [each for each in COMMANDS if each != "check"])
def test_other_commands_report_the_first_wrong_line(command):
    assert_output(command, "# Soup\nbad\n-\n", "line 2: unknown line\n", 1)


def test_only_does_not_hide_wrong_lines():
    assert_output(
        "check --only Tea",
        "# Soup\nbad\n-\n",
        "line 2: unknown line\nline 3: missing text\n",
        1,
    )


def test_each_line_gets_its_first_message_only():
    assert_wrong_lines(
        "-\n- : x\n# A\n- : x\n",
        "line 1: missing text",
        "line 2: no recipe yet",
        "line 4: missing name",
    )


def test_wrong_first_title_starts_a_recipe():
    text = "#\nserves: 2\n- salt\nserves: 2\n"
    assert_wrong_lines(text, "line 1: missing text", "line 4: too late")


@pytest.mark.parametrize(
    "title, message", [("#", "missing text"), ("# a", "duplicate title")]
)
def test_wrong_title_starts_a_new_recipe(title, message):
    text = f"# A\nserves: 1\n- salt\n{title}\nserves: 2\nserves: 2\n"
    assert_wrong_lines(text, f"line 4: {message}", "line 6: given twice")


def test_titles_are_still_compared_after_wrong_titles():
    assert_wrong_lines(
        "#\n# A\n#\n# a\n# A\n",
        "line 1: missing text",
        "line 3: missing text",
        "line 4: duplicate title",
        "line 5: duplicate title",
    )


@pytest.mark.parametrize(
    "line, message",
    [
        ("-", "missing text"),
        (">", "missing text"),
        ("- : 1", "missing name"),
        ("- egg: x", "bad amount"),
    ],
)
def test_wrong_ingredient_or_step_makes_information_too_late(line, message):
    text = f"# A\n{line}\nserves: 2\n"
    assert_wrong_lines(text, f"line 2: {message}", "line 3: too late")


def test_unknown_line_does_not_make_information_too_late():
    assert_wrong_lines("# A\nbad\nserves: 2\n", "line 2: unknown line")


@pytest.mark.parametrize("key", ["serves", "time", "tags"])
def test_key_with_bad_value_has_been_given(key):
    text = f"# A\n{key}:\n{key}:\n"
    assert_wrong_lines(text, "line 2: bad value", "line 3: given twice")


def test_information_before_the_first_title_is_not_given():
    assert_wrong_lines("serves: x\n# A\nserves: 1\n", "line 1: no recipe yet")
