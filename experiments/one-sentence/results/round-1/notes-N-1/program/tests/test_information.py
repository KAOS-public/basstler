import pytest

from errors import RecipeError
from main import show
from recipes import parse


@pytest.mark.parametrize(
    "line", ["serves: 4", "serves:4", " \tserves \t:\t 4 \t"]
)
def test_serves_is_read(line):
    assert parse(f"# Soup\n{line}\n- water")[0].information == {"serves": 4}


def test_every_recipe_has_its_own_information():
    recipes = parse("# A\n\nserves: 1\n# B\n# C\nserves: 20\n> Stir.")
    assert [recipe.information for recipe in recipes] == [
        {"serves": 1},
        {},
        {"serves": 20},
    ]


def test_show_prints_information_below_the_title():
    text = "# Soup\n  serves\t:4\n> Boil it.\n- water: 2 l\n# Tea\nserves: 1"
    assert show(parse(text)) == [
        "# Soup",
        "serves: 4",
        "- water: 2 l",
        "> Boil it.",
        "",
        "# Tea",
        "serves: 1",
    ]


@pytest.mark.parametrize(
    "text, message",
    [
        ("serves 4", "line 1: unknown line"),
        ("# A\nserves", "line 2: unknown line"),
        ("# A\n: 4", "line 2: unknown line"),
        ("# A\nServes: 4", "line 2: unknown line"),
        ("# A\nportions: 4", "line 2: unknown line"),
        ("# A\nserves 4: 4", "line 2: unknown line"),
        ("# A\n- salt\nportions: 4", "line 3: unknown line"),
        ("serves: 4", "line 1: no recipe yet"),
        ("serves: x\n# A", "line 1: no recipe yet"),
        ("# A\n- salt\nserves: 4", "line 3: too late"),
        ("# A\n> Stir.\nserves: 4", "line 3: too late"),
        ("# A\nserves: 4\n- salt\nserves: x", "line 4: too late"),
        ("# A\nserves: 4\nserves: 4", "line 3: given twice"),
        ("# A\nserves: 4\nserves:", "line 3: given twice"),
        ("# A\nserves:", "line 2: bad value"),
        ("# A\nserves: \t", "line 2: bad value"),
        ("# A\nserves: 0", "line 2: bad value"),
        ("# A\nserves: 04", "line 2: bad value"),
        ("# A\nserves: -1", "line 2: bad value"),
        ("# A\nserves: 1.5", "line 2: bad value"),
        ("# A\nserves: 1/2", "line 2: bad value"),
        ("# A\nserves: 4 people", "line 2: bad value"),
        ("# A\nserves: 4: 5", "line 2: bad value"),
        ("# A\nserves: ٤", "line 2: bad value"),
    ],
)
def test_wrong_information_lines(text, message):
    with pytest.raises(RecipeError) as error:
        parse(text)
    assert str(error.value) == message
