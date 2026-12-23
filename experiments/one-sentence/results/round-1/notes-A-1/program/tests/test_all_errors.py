import pytest
from test_information import run

OTHERS = [
    "titles",
    "show",
    "names",
    "buy",
    "buy --all",
    "scale 2",
    "time",
    "json",
    "tags",
    "tagged x",
]


def wrong(*messages):
    return "".join(f"line {message}\n" for message in messages), 1


def test_every_wrong_line_in_text_order():
    text = "# Soup\n- water: x\n\n> Boil.\nwater\n- salt\n>"
    expected = wrong("2: bad amount", "5: unknown line", "7: missing text")
    assert run("check", text) == expected


@pytest.mark.parametrize("command", OTHERS)
def test_other_commands_report_the_first_only(command):
    text = "# Soup\n- water: x\nwater"
    assert run(command, text) == wrong("2: bad amount")


@pytest.mark.parametrize(
    "text, messages",
    [
        ("-\n- : x", ["1: missing text", "2: no recipe yet"]),
        ("- a: x\nserves: 0", ["1: no recipe yet", "2: no recipe yet"]),
        ("#\nserves: 4\n- salt", ["1: missing text"]),
        (
            "#\n#\n# A\n# a",
            ["1: missing text", "2: missing text", "4: duplicate title"],
        ),
    ],
)
def test_wrong_title_starts_a_recipe(text, messages):
    assert run("check", text) == wrong(*messages)


def test_wrong_title_line_ends_the_recipe_before_it():
    text = "# A\nserves: 1\n- salt\n# a\nserves: 2\nserves: 3\n#\nserves: 4"
    expected = wrong("4: duplicate title", "6: given twice", "7: missing text")
    assert run("check", text) == expected


@pytest.mark.parametrize(
    "line, message",
    [
        ("-", "missing text"),
        (">", "missing text"),
        ("- ?", "missing name"),
        ("- salt: 0", "bad amount"),
    ],
)
def test_wrong_part_makes_information_too_late(line, message):
    text = f"# A\n{line}\nserves: 4\nserves: 4"
    expected = wrong(f"2: {message}", "3: too late", "4: too late")
    assert run("check", text) == expected


def test_key_with_bad_value_has_been_given():
    text = "# A\nserves: 0\nserves: 4\nserves: x\ntime: 1 min"
    assert run("check", text) == wrong(
        "2: bad value", "3: given twice", "4: given twice"
    )


def test_unknown_line_stands_for_nothing():
    text = "water\n# A\nwater\nserves: 4"
    assert run("check", text) == wrong("1: unknown line", "3: unknown line")


def test_wrong_lines_go_before_a_missing_recipe():
    expected = wrong("1: unknown line", "2: unknown line")
    assert run("check --only Tea", "a\nb") == expected
