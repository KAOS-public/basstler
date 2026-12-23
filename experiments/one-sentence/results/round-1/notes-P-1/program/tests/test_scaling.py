from fractions import Fraction

from recipes import Ingredient, Recipe
from scaling import scale_recipe


def soup():
    ingredients = [Ingredient("water", Fraction(1), "l"), Ingredient("salt")]
    return Recipe("Soup", ingredients, ["Boil it."], {"serves": 4})


def test_scales_amounts_and_servings():
    water = Ingredient("water", Fraction(3, 2), "l")
    assert scale_recipe(soup(), 6) == Recipe(
        "Soup", [water, Ingredient("salt")], ["Boil it."], {"serves": 6}
    )


def test_amounts_stay_exact():
    assert scale_recipe(soup(), 3).ingredients[0].amount == Fraction(3, 4)


def test_leaves_the_recipe_unchanged():
    recipe = soup()
    scale_recipe(recipe, 6)
    assert recipe == soup()
