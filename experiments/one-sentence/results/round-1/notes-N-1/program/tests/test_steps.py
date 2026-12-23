import json

import pytest

from errors import EveryRecipeError, RecipeError
from json_text import recipes_json
from main import scale, show
from recipes import parse, read_contents

BREAD = "# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}."


def shown_steps(text):
    return [line for line in show(parse(text)) if line.startswith(">")]


def messages(text):
    with pytest.raises(EveryRecipeError) as caught:
        read_contents(text, every_wrong_line=True)
    return str(caught.value).splitlines()


def test_example_of_the_requirement():
    assert shown_steps(BREAD) == ["> Mix 500 g flour and salt."]
    assert scale(parse(BREAD), 4)[-1] == "> Mix 1000 g flour and salt."


def test_json_prints_the_filled_steps():
    printed = json.loads(recipes_json(parse(BREAD)))
    assert printed[0]["steps"] == ["Mix 500 g flour and salt."]


@pytest.mark.parametrize(
    "ingredient, named, printed",
    [
        ("- egg: 3", "egg", "3 egg"),
        ("- Olive  Oil: 1 1/2 cup ?", " olive \t oil ", "1.5 cup Olive Oil"),
        ("- pepper ?", "PEPPER", "pepper"),
        ("- x: 0.001", "x", "0.01 x"),
        ("- {a: 1", "{a", "1 {a"),
    ],
)
def test_what_replaces_the_braces(ingredient, named, printed):
    text = f"# A\n{ingredient}\n> <{{{named}}}>"
    assert shown_steps(text) == [f"> <{printed}>"]


def test_the_first_line_counts_also_below_the_step():
    text = "# A\n> {a}{A}\n- A: 1 g\n- a: 2 g"
    assert shown_steps(text) == ["> 1 g A1 g A"]


def test_used_recipe_is_named_without_the_mark():
    text = "# Pizza\n- @Dough: 2\n> Roll {dough}.\n# Dough\nserves: 4"
    assert shown_steps(text) == ["> Roll 2 Dough."]


@pytest.mark.parametrize("step", ["a { b", "a } b", "}{", "} {a} {"])
def test_lone_braces_stay(step):
    printed = step.replace("{a}", "a")
    assert shown_steps(f"# A\n- a\n> {step}") == [f"> {printed}"]


@pytest.mark.parametrize(
    "text, line",
    [
        ("# A\n> {}", 2),
        ("# A\n- a\n> {a} {b}", 3),
        ("# A\n- a\n> {{a}}", 3),
        ("# A\n> {a}\n# B\n- a", 2),
        ("# A\n- @B: 1\n> {@B}\n# B\nserves: 1", 3),
        ("# A\n- @B: 1\n> {flour}\n# B\nserves: 1\n- flour", 3),
    ],
)
def test_unknown_ingredient(text, line):
    with pytest.raises(RecipeError) as caught:
        parse(text)
    assert str(caught.value) == f"line {line}: unknown ingredient"


@pytest.mark.parametrize(
    "ingredient, name, message",
    [
        ("- a: x", "a", "bad amount"),
        ("- @b: 1", "b", "unknown recipe"),
        ("- @A: 1", "A", "circular recipe"),
    ],
)
def test_wrong_ingredient_lines_do_not_count(ingredient, name, message):
    text = f"# A\nserves: 1\n> {{{name}}}\n{ingredient}"
    assert messages(text) == [
        "line 3: unknown ingredient",
        f"line 4: {message}",
    ]


def test_a_later_right_line_counts():
    assert messages("# A\n- @b: 1\n- b: 2\n> {b}") == ["line 2: unknown recipe"]


def test_older_messages_go_first():
    assert messages("> {a}\n# A\n>") == [
        "line 1: no recipe yet",
        "line 3: missing text",
    ]
