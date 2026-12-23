import pytest
from test_optional import output, run

BREAD = "# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}."


def wrong(*messages):
    return 1, "".join(f"line {message}\n" for message in messages), ""


def last_shown(text):
    return output(text, "show")[-1]


def test_show_and_scale():
    assert last_shown(BREAD) == "> Mix 500 g flour and salt."
    assert output(BREAD, "scale", "4")[-1] == "> Mix 1000 g flour and salt."


def test_json():
    assert '"steps":["Mix 500 g flour and salt."]' in output(BREAD, "json")[0]


def test_only():
    text = f"# Tea\n{BREAD}"
    assert output(text, "show", "--only", "bread")[-1] == "> Mix 500 g flour and salt."


def test_spelled_as_in_the_line_below_without_optional_mark():
    text = "# A\n> {  olive\t OIL }!\n- Olive  oil: 1 1/2 ?"
    assert output(text, "show") == ["# A", "- Olive oil: 1.5 ?", "> 1.5 Olive oil!"]


def test_first_line_of_a_name_counts():
    assert last_shown("# A\n- egg: 1\n- Egg: 2\n> {EGG}") == "> 1 egg"


def test_sub_recipe_without_mark_and_scaled():
    text = "# A\nserves: 1\n- @Dough: 2\n> Roll {dough}.\n# Dough\nserves: 1"
    assert "> Roll 2 Dough." in output(text, "show")
    assert "> Roll 6 Dough." in output(text, "scale", "3")


@pytest.mark.parametrize(
    "step, shown",
    [
        ("{a", "{a"),
        ("a} {a}} {", "a} 2 a} {"),
        ("{a}{a}", "2 a2 a"),
        ("{{x} {a}", "3 {x 2 a"),
    ],
)
def test_braces(step, shown):
    text = f"# A\n- a: 2\n- {{x: 3\n> {step}"
    assert last_shown(text) == f"> {shown}"


@pytest.mark.parametrize("step", ["{}", "{b}", "{@a}", "{a}{b}{c}", "{{a}"])
def test_unknown_ingredient(step):
    text = f"# A\n- a\n> {step}\n# B\n- b"
    assert run(text, "check") == wrong("3: unknown ingredient")


def test_ingredients_of_a_used_recipe_do_not_count():
    text = "# A\n- @B: 1\n> {egg}\n# B\nserves: 1\n- egg"
    assert run(text, "check") == wrong("3: unknown ingredient")


@pytest.mark.parametrize(
    "line, message",
    [
        ("- b: 0", "bad amount"),
        ("- @b: 1", "unknown recipe"),
        ("- @A: 1", "no serves"),
    ],
)
def test_wrong_ingredient_line_does_not_count(line, message):
    name = "A" if "@A" in line else "b"
    text = f"# A\n> {{{name}}}\n{line}"
    expected = wrong("2: unknown ingredient", f"3: {message}")
    assert run(text, "check") == expected


def test_circular_line_does_not_count():
    text = "# A\nserves: 1\n- @A: 1\n> {A}"
    expected = wrong("3: circular recipe", "4: unknown ingredient")
    assert run(text, "check") == expected


def test_later_right_line_counts_after_a_wrong_one():
    text = "# A\n> {b}\n- @b: 1\n- b: 2"
    assert run(text, "check") == wrong("3: unknown recipe")
