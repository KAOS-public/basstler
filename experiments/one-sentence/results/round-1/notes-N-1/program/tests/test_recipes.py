from fractions import Fraction

import pytest

from names import Name
from recipes import Ingredient, Recipe, parse


def test_lines_belong_to_the_recipe_above():
    text = "# Soup\n- water\n> Boil it.\n# Toast\n> Toast it.\n- bread\n"
    assert parse(text) == [
        Recipe(Name("Soup"), [Ingredient(Name("water"))], ["Boil it."]),
        Recipe(Name("Toast"), [Ingredient(Name("bread"))], ["Toast it."]),
    ]


@pytest.mark.parametrize(
    "line, ingredient",
    [
        ("- salt", Ingredient(Name("salt"))),
        ("- egg: 3", Ingredient(Name("egg"), Fraction(3))),
        ("- flour: 200 g", Ingredient(Name("flour"), Fraction(200), "g")),
        ("-egg:3", Ingredient(Name("egg"), Fraction(3))),
        ("- milk: 0.5 l", Ingredient(Name("milk"), Fraction(1, 2), "l")),
        ("- milk: 10.050", Ingredient(Name("milk"), Fraction(201, 20))),
        ("- butter: 1/2 cup", Ingredient(Name("butter"), Fraction(1, 2), "cup")),
        ("- butter: 3/2", Ingredient(Name("butter"), Fraction(3, 2))),
        ("- sugar: 1 1/2 cup", Ingredient(Name("sugar"), Fraction(3, 2), "cup")),
        ("- sugar:2 \t 10/20", Ingredient(Name("sugar"), Fraction(5, 2))),
        (" - brown  sugar \t:\t 10 \t tbsp \t", Ingredient(Name("brown sugar"), Fraction(10), "tbsp")),
    ],
)
def test_ingredient_forms(line, ingredient):
    assert parse(f"# A\n{line}")[0].ingredients == [ingredient]
