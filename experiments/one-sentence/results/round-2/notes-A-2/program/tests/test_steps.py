"""Names in braces inside the steps."""

import pytest
from test_main import assert_output, run_main

BREAD = "# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}.\n"


@pytest.mark.parametrize(
    "command, amount, servings", [("show", "500", 2), ("scale 4", "1000", 4)]
)
def test_example(command, amount, servings):
    output = (
        f"# Bread\nserves: {servings}\n- flour: {amount} g\n- salt\n"
        f"> Mix {amount} g flour and salt.\n"
    )
    assert_output(command, BREAD, output)


def test_json_fills_in_the_names():
    output = (
        '[{"title":"A","ingredients":[{"name":"egg","amount":1.5}],'
        '"steps":["Beat 1.5 egg."]}]\n'
    )
    assert_output("json", "# A\n- egg: 1 1/2\n> Beat {egg}.\n", output)


@pytest.mark.parametrize(
    "ingredients, step, printed",
    [
        ("- Brown  Sugar: 2 g ?", "{ brown \t sugar }", "2 g Brown Sugar"),
        ("- egg?", "{EGG}{egg}", "eggegg"),
        ("- egg: 1\n- Egg: 2", "{Egg}", "1 egg"),
        ("- a{b", "{a{b}", "a{b"),
        ("- a", "} {a}} { {", "} a} { {"),
        ("- a", "{a} {b", "a {b"),
        ("- \\1", "{\\1}", "\\1"),
    ],
)
def test_braces(ingredients, step, printed):
    text = f"# A\n> {step}\n{ingredients}\n"
    result = run_main(["show"], text.encode())
    assert result.stdout.decode().splitlines()[-1] == f"> {printed}"


@pytest.mark.parametrize("command, servings", [("show", 2), ("scale 4", 4)])
def test_recipe_as_ingredient(command, servings):
    text = "# A\nserves: 2\n- @dough: 2\n> Use {Dough}.\n# Dough\nserves: 1\n"
    output = (
        f"# A\nserves: {servings}\n- @dough: {servings}\n> Use {servings} dough.\n"
    )
    assert_output(f"{command} --only A", text, output)


@pytest.mark.parametrize(
    "text, number",
    [
        ("# A\n> {}\n- egg\n", 2),
        ("# A\n> { }\n", 2),
        ("# A\n- egg\n> {egg} {ham}\n", 3),
        ("# A\n> {egg}\n# B\n- egg\n", 2),
        ("# A\n> {@B}\n- @B: 1\n# B\nserves: 1\n", 2),
        ("# A\n> {egg}\n- @B: 1\n# B\nserves: 1\n- egg\n", 2),
    ],
)
def test_unknown_ingredient(text, number):
    assert_output("check", text, f"line {number}: unknown ingredient\n", 1)


@pytest.mark.parametrize(
    "line, others, message",
    [
        ("- B: x", "", "bad amount"),
        ("- @B: 1", "", "unknown recipe"),
        ("- @B: 1", "# B\n", "no serves"),
        ("- @B: 1", "# B\nserves: 1\n- @A: 1\n", "circular recipe"),
    ],
)
def test_wrong_ingredient_line_does_not_count(line, others, message):
    text = f"# A\nserves: 1\n> {{B}}\n{line}\n{others}"
    errors = f"line 3: unknown ingredient\nline 4: {message}\n"
    if message == "circular recipe":
        errors += "line 7: circular recipe\n"
    assert_output("check", text, errors, 1)
    assert_output("show", text, "line 3: unknown ingredient\n", 1)


def test_right_line_counts_after_a_wrong_one():
    text = "# A\n> {B}\n- @B: 1\n- b\n"
    assert_output("check", text, "line 3: unknown recipe\n", 1)
