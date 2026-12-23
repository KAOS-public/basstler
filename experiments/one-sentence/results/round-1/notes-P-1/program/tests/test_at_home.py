"""Lines with "+": what is at home, taken away by "buy" and listed by "stock"."""

import pytest
from test_main import run
from test_references import output

from recipes import Ingredient, RecipeError, parse, read_contents


@pytest.mark.parametrize(
    "line, ingredient",
    [
        ("+ salt", Ingredient("salt")),
        ("+flour:1 kg", Ingredient("flour", 1, "kg")),
        (" \t+ \t olive \t oil : 2 \t", Ingredient("olive oil", 2)),
        ("+ pepper?", Ingredient("pepper?")),
        ("+ pepper ?", Ingredient("pepper ?")),
        ("+ @Dough", Ingredient("@Dough")),
        ("+ @Dough: 2 g", Ingredient("@Dough", 2, "g")),
        ("+ @", Ingredient("@")),
    ],
)
def test_read(line, ingredient):
    assert read_contents(line).at_home == [ingredient]


def test_lines_at_home_are_no_part_of_a_recipe():
    assert parse("+ salt\n# A")[0].ingredients == []


@pytest.mark.parametrize(
    "text, message",
    [
        ("+", "line 1: missing text"),
        ("# A\n+", "line 2: missing text"),
        ("# A\n+ x", "line 2: too late"),
        ("#\n+ x: y", "line 1: missing text"),
        ("# A\n+ : y", "line 2: too late"),
        ("+ : y", "line 1: missing name"),
        ("+ :", "line 1: missing name"),
        ("+ x:", "line 1: bad amount"),
        ("+ x: 0", "line 1: bad amount"),
        ("+ x: 1?", "line 1: bad amount"),
        ("+ x: 1 ?", "line 1: bad amount"),
    ],
)
def test_wrong_line(text, message):
    with pytest.raises(RecipeError, match=f"^{message}$"):
        parse(text)


def test_check_reports_every_wrong_line_at_home():
    text = "+ x: 0\n#\n+ y\n"
    lines = "line 1: bad amount\nline 2: missing text\nline 3: too late\n"
    assert output("check", text=text) == (lines, 1)


def test_late_line_does_not_count_as_ingredient():
    text = "# A\n+ x\nserves: 1\n"
    assert output("check", text=text) == ("line 2: too late\n", 1)


@pytest.mark.parametrize(
    "home, needed, lines",
    [
        ("+ x", "- x: 1\n- x: 1 g\n- y: 1", "y: 1\n"),
        ("+ x: 1\n+ x", "- x: 5", "nothing\n"),
        ("+ x: 1", "- x: 3", "x: 2\n"),
        ("+ x: 3", "- x: 3", "nothing\n"),
        ("+ x: 4", "- x: 3", "nothing\n"),
        ("+ x: 1\n+ x: 1", "- x: 3\n- x: 1", "x: 2\n"),
        ("+ x: 1 kg", "- x: 1200 g", "x: 200 g\n"),
        ("+ x: 100 g", "- x: 1.2 kg", "x: 1.1 kg\n"),
        ("+ x: 500 ml", "- x: 2 l", "x: 1.5 l\n"),
        ("+ x: 1 cup", "- x: 2 g\n- x: 3", "x: 3\nx: 2 g\n"),
        ("+ x: 5 g", "- x: 5 g\n- x: 1", "x: 1\n"),
        ("+ x: 1/3", "- x: 1/3", "nothing\n"),
        ("+ x: 999 g", "- x: 999.001 g", "x: 0.01 g\n"),
        ("+ x: 1", "- x", "nothing\n"),
        ("+ x: 1 cup", "- x", "nothing\n"),
        ("+ x: 9", "- x\n- x: 1", "nothing\n"),
        ("+ x: 1 cup", "- x\n- x: 1", "x: 1\n"),
        ("+ OLIVE  oil: 1", "- Olive Oil: 2", "Olive Oil: 1\n"),
        ("+ X: 1", "- x\n- y", "y\n"),
    ],
)
def test_buy(home, needed, lines):
    assert output("buy", text=f"{home}\n# A\n{needed}\n") == (lines, 0)


def test_buy_takes_away_from_recipes_inside_and_optional_lines():
    text = (
        "+ flour: 100 g\n+ Dough\n# A\n- @Dough: 2\n- salt?\n"
        "# Dough\nserves: 1\n- flour: 100 g\n"
    )
    assert output("buy", "--only", "A", text=text) == ("flour: 100 g\n", 0)
    assert output("buy", "--all", "--only", "A", text=text) == (
        "flour: 100 g\nsalt\n",
        0,
    )


@pytest.mark.parametrize(
    "text, lines",
    [
        ("", "nothing\n"),
        ("# A\n- x\n", "nothing\n"),
        ("+ b\n+ a: 600 g\n+ A: 0.4 kg\n+ a: 1 cup\n", "a: 1 cup\na: 1 kg\nb\n"),
        ("+ Salt: 1 g\n+ salt\n+ SALT: 2\n+ salt\n", "Salt\n"),
        ("+ x?\n+ @y: 2\n# x\n", "@y: 2\nx?\n"),
    ],
)
def test_stock(text, lines):
    assert output("stock", text=text) == (lines, 0)


def test_stock_with_only():
    text = "+ x\n# A\n"
    assert output("stock", "--only", "a", text=text) == ("x\n", 0)
    assert output("stock", "--only", "B", text=text) == ("cannot: no recipe B\n", 3)


def test_stock_takes_no_argument():
    result = run("stock", "--all")
    assert (result.stderr, result.returncode) == (b"usage: too many arguments\n", 2)


@pytest.mark.parametrize(
    "arguments, lines",
    [
        (("show",), "# A\n- x\n"),
        (("json",), '[{"title":"A","ingredients":[{"name":"x"}],"steps":[]}]\n'),
        (("names",), "x\n"),
    ],
)
def test_other_commands_leave_out_what_is_at_home(arguments, lines):
    assert output(*arguments, text="+ y\n# A\n- x\n") == (lines, 0)
