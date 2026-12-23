"""Recipes inside recipes: ingredient lines like "- @Dough: 2"."""

import pytest
from test_main import run

from recipes import RecipeError, parse

DOUGH = "# Dough\nserves: 4\n- flour: 1 kg\n- salt ?\n"
PIZZA = "# Pizza\nserves: 2\n- @ dough : 2 \n- Flour: 100 g\n"


def output(*arguments, text):
    result = run(*arguments, text=text.encode())
    return result.stdout.decode(), result.returncode


@pytest.mark.parametrize("text", [PIZZA + DOUGH, DOUGH + PIZZA])
def test_recipe_may_stand_above_or_below(text):
    assert output("check", text=text) == ("ok\n", 0)


@pytest.mark.parametrize(
    "arguments, lines",
    [
        (("show",), "# Pizza\nserves: 2\n- @dough: 2\n- Flour: 100 g\n"),
        (("scale", "3"), "# Pizza\nserves: 3\n- @dough: 3\n- Flour: 150 g\n"),
        (
            ("json",),
            '[{"title":"Pizza","serves":2,"ingredients":[{"recipe":"dough",'
            '"amount":2},{"name":"Flour","amount":100,"unit":"g"}],"steps":[]}]\n',
        ),
        (("buy",), "flour: 600 g\n"),
        (("buy", "--all"), "flour: 600 g\nsalt\n"),
        (("names",), "flour\nsalt\n"),
    ],
)
def test_commands_for_the_outer_recipe(arguments, lines):
    assert output(*arguments, "--only", "Pizza", text=PIZZA + DOUGH) == (lines, 0)


def test_inner_recipe_still_counts_by_itself():
    assert output("buy", text=PIZZA + DOUGH) == ("flour: 1.6 kg\n", 0)


def test_any_depth_and_several_uses():
    text = (
        "# A\n- @B: 1\n- @C: 3\n# B\nserves: 2\n- @C: 4\n- x: 1\n"
        "# C\nserves: 2\n- y: 1\n"
    )
    assert output("buy", "--only", "A", text=text) == ("x: 0.5\ny: 2.5\n", 0)


@pytest.mark.parametrize(
    "arguments, lines",
    [(("buy",), "nothing\n"), (("buy", "--all"), "x: 1\n"), (("names",), "x\n")],
)
def test_optional_line_makes_all_it_brings_optional(arguments, lines):
    text = "# A\n- @B: 1?\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n- x: 1\n"
    assert output(*arguments, "--only", "A", text=text) == (lines, 0)


def test_optional_line_is_shown_as_such():
    text = "# A\n- @B: 1 ?\n# B\nserves: 1\n"
    assert output("show", "--only", "A", text=text) == ("# A\n- @B: 1 ?\n", 0)
    assert '{"recipe":"B","amount":1,"optional":true}' in output("json", text=text)[0]


@pytest.mark.parametrize(
    "arguments, lines",
    [(("names",), "EGG\n"), (("buy",), "EGG: 2\n")],
)
def test_first_spelling_is_that_of_the_replaced_text(arguments, lines):
    text = "# A\n- @B: 1\n- egg: 1\n# B\nserves: 1\n- EGG: 1\n"
    assert output(*arguments, "--only", "A", text=text) == (lines, 0)


def wrong_lines(text):
    with pytest.raises(RecipeError) as error:
        parse(text)
    return error.value.lines


@pytest.mark.parametrize(
    "line, message",
    [
        ("- @", "missing name"),
        ("- @ : 2", "missing name"),
        ("- @?", "missing name"),
        ("- @B", "bad amount"),
        ("- @B:", "bad amount"),
        ("- @B: 0", "bad amount"),
        ("- @B: 2 g", "bad amount"),
        ("- @X: 1", "unknown recipe"),
        ("- @B: 1", "no serves"),
        ("- @A: 1", "no serves"),
    ],
)
def test_wrong_line(line, message):
    assert wrong_lines(f"# A\n{line}\n# B\n") == [f"line 2: {message}"]


@pytest.mark.parametrize(
    "text, lines",
    [
        ("# A\nserves: 1\n- @a: 1", ["3: circular recipe"]),
        # Every line on a circle is wrong, a line that only leads to one is not.
        (
            "# S\n- @A: 1\n# A\nserves: 1\n- @B: 1\n# B\nserves: 1\n- @C: 1\n"
            "- @A: 1\n# C\nserves: 1\n- @A: 1 ?",
            [f"{n}: circular recipe" for n in (5, 8, 9, 12)],
        ),
        # A line that is wrong for another reason closes no circle.
        ("# A\n- @B: 1\n# B\nserves: 1\n- @A: 1", ["5: no serves"]),
        ("# A\nserves: 1\n- @B: 1\n# B\nserves: 1\n- @A: 1 g", ["6: bad amount"]),
        # A wrong serves line gives no serves.
        ("# A\n- @B: 1\n# B\nserves: 0", ["2: no serves", "4: bad value"]),
        # Lines under a wrong title are judged too, but are on no circle.
        (
            "# A\nserves: 1\n# A\n- @A: 1\n- @X: 1",
            ["3: duplicate title", "5: unknown recipe"],
        ),
        ("- @X: 1", ["1: no recipe yet"]),
    ],
)
def test_wrong_lines(text, lines):
    assert wrong_lines(text) == [f"line {line}" for line in lines]


def chain(length, last):
    recipes = [f"# R{n}\nserves: 1\n- @R{n + 1}: 1\n" for n in range(length)]
    return "".join(recipes) + f"# R{length}\nserves: 1\n{last}\n"


def test_very_deep_recipes():
    assert output("buy", "--only", "R0", text=chain(5000, "- x: 1")) == ("x: 1\n", 0)


def test_very_long_circle():
    assert len(wrong_lines(chain(5000, "- @R0: 1"))) == 5001


def test_many_ways_to_the_same_recipe():
    recipes = [
        f"# R{n}\nserves: 1\n- @R{n + 1}: 1\n- @R{n + 1}: 1\n" for n in range(60)
    ]
    text = "".join(recipes) + "# R60\nserves: 1\n- x: 1\n"
    assert output("buy", "--only", "R0", text=text) == (f"x: {2**60}\n", 0)
