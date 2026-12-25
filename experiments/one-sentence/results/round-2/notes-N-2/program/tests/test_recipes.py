from fractions import Fraction

import pytest

from names import Name
from errors import TextError
from recipes import Ingredient, Recipe, parse


def test_parts_belong_to_the_recipe_above():
    text = "# Soup\n- water\n> Boil it.\n- salt\n# Tea\n> Steep.\n"
    assert parse(text).recipes == [
        Recipe(
            Name("Soup"),
            [Ingredient(Name("water")), Ingredient(Name("salt"))],
            ["Boil it."],
        ),
        Recipe(Name("Tea"), [], ["Steep."]),
    ]


@pytest.mark.parametrize(
    "line, ingredient",
    [
        ("- salt", Ingredient(Name("salt"))),
        ("- egg: 3", Ingredient(Name("egg"), 3)),
        ("- flour: 200 g", Ingredient(Name("flour"), 200, "g")),
        (" -\tbrown sugar \t:\t 10 \t tbsp \t", Ingredient(Name("brown sugar"), 10, "tbsp")),
        ("- egg:3", Ingredient(Name("egg"), 3)),
        ("- milk: 0.5 l", Ingredient(Name("milk"), Fraction(1, 2), "l")),
        ("- milk: 10.05", Ingredient(Name("milk"), Fraction(201, 20))),
        ("- milk: 2.50 l", Ingredient(Name("milk"), Fraction(5, 2), "l")),
        ("- butter: 1/2 cup", Ingredient(Name("butter"), Fraction(1, 2), "cup")),
        ("- butter:3/2", Ingredient(Name("butter"), Fraction(3, 2))),
        ("- sugar: 1 1/2 cup", Ingredient(Name("sugar"), Fraction(3, 2), "cup")),
        ("- sugar:\t2 \t 10/4\tcup", Ingredient(Name("sugar"), Fraction(9, 2), "cup")),
    ],
)
def test_ingredient_forms(line, ingredient):
    assert parse(f"# A\n{line}").recipes[0].ingredients == [ingredient]


@pytest.mark.parametrize(
    "rest",
    ["", "200g", "0", "05", "-1", "+1", "1,5",
     "0.0", "0.000 g", "00.5", "01.5", ".5", "5.", "1.2.3", "1. 5", "1 .5", "0.5l",
     "0/2", "1/0", "01/2", "1/02", "1 /2", "1/ 2", "1/2/3", "1/2cup", "1.5/2", "1/2.5",
     "0 1/2", "01 1/2", "1.5 1/2", "1 0.5", "1 2", "1 1 1/2", "-1/2", "\u00bd", "g", "3 G", "3 g.", "3 é",
     "3 a b", "3: 4", "\u0663", "1\u0663", "3\u00a0g", "3\r"],
)
def test_bad_amount(rest):
    with pytest.raises(TextError, match="^line 2: bad amount$"):
        parse(f"# A\n- flour: {rest}\n")


@pytest.mark.parametrize(
    "line, servings",
    [
        ("serves: 4", 4),
        ("serves:4", 4),
        (" \tserves \t:\t 10 \t", 10),
        ("serves: " + "9" * 5000, 10**5000 - 1),
    ],
)
def test_servings(line, servings):
    assert parse(f"# A\n{line}\n- salt").recipes[0].information == {"serves": servings}


def test_each_recipe_has_its_own_information():
    recipes = parse("# A\nserves: 1\n\n# B\n# C\nserves: 2\n> Mix.").recipes
    assert [one.information for one in recipes] == [{"serves": 1}, {}, {"serves": 2}]


@pytest.mark.parametrize(
    "value",
    ["", "0", "04", "-1", "+1", "1.5", "4.0", "1/2", "4/1", "1 1/2", "four",
     "4 people", "1 0", ": 4", "4:", "\u0663", "4\u00a0"],
)
def test_bad_value(value):
    with pytest.raises(TextError, match="^line 2: bad value$"):
        parse(f"# A\nserves: {value}\n")


@pytest.mark.parametrize(
    "text, message",
    [
        ("serves: 4", "line 1: no recipe yet"),
        ("serves:", "line 1: no recipe yet"),
        ("# A\n- salt\nserves: 4", "line 3: too late"),
        ("# A\n> Mix.\nserves: 4", "line 3: too late"),
        ("# A\nserves: 4\n- salt\nserves: 0", "line 4: too late"),
        ("# A\nserves: 4\nserves: 4", "line 3: given twice"),
        ("# A\nserves: 4\nserves:", "line 3: given twice"),
        ("# A\nserves 4", "line 2: unknown line"),
        ("# A\nserves", "line 2: unknown line"),
        ("# A\n: 4", "line 2: unknown line"),
        ("# A\n \t: 4", "line 2: unknown line"),
        ("# A\nServes: 4", "line 2: unknown line"),
        ("# A\nser ves: 4", "line 2: unknown line"),
        ("# A\ncost: 4", "line 2: unknown line"),
        ("serves 4", "line 1: unknown line"),
        ("# A\n- salt\ncost: 4", "line 3: unknown line"),
    ],
)
def test_wrong_information_line(text, message):
    with pytest.raises(TextError, match=f"^{message}$"):
        parse(text)


def test_steps_are_not_ingredients():
    assert parse("# A\n> : 0").recipes[0].steps == [": 0"]


def test_an_ingredient_may_stand_twice_and_keeps_each_spelling():
    ingredients = parse("# A\n- Olive \t Oil\n- olive oil: 2").recipes[0].ingredients
    assert [str(one.name) for one in ingredients] == ["Olive Oil", "olive oil"]
    assert ingredients[0].name == ingredients[1].name


@pytest.mark.parametrize(
    "first, second",
    [
        ("Soup", "Soup"),
        ("Olive Oil", "olive \t  OIL"),
        ("Crème", "CRÈME"),
        ("Maß", "MAẞ"),
    ],
)
def test_a_title_may_not_be_used_twice(first, second):
    with pytest.raises(TextError, match="^line 3: duplicate title$"):
        parse(f"# {first}\n# Tea\n#{second}\n")


@pytest.mark.parametrize(
    "first, second",
    [("Maß", "MASS"), ("Olive Oil", "OliveOil"), ("A B", "A\u00a0B")],
)
def test_different_titles(first, second):
    assert len(parse(f"# {first}\n# {second}").recipes) == 2
