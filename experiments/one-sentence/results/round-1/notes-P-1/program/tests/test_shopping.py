from fractions import Fraction

import pytest

from recipes import Ingredient, parse
from shopping import shopping_list


@pytest.mark.parametrize(
    "text, lines",
    [
        ("", []),
        ("# A\n- salt\n# B\n- salt", [Ingredient("salt")]),
        # Exact sums: nothing is rounded before the end.
        ("# A\n- oil: 1/3 l\n- oil: 1/3 l\n- oil: 1/3 l", [Ingredient("oil", 1, "l")]),
        # Amounts without a unit are added up apart from those with one.
        (
            "# A\n- egg: 1 g\n- egg: 2\n# B\n- egg: 1/2\n- egg",
            [Ingredient("egg", Fraction(5, 2)), Ingredient("egg", 1, "g")],
        ),
        # ml and l are one sum, printed in l from 1000 ml up.
        (
            "# A\n- milk: 1 l\n- milk: 5 ml",
            [Ingredient("milk", Fraction(201, 200), "l")],
        ),
        # So are g and kg, across recipes and spellings of the name.
        (
            "# A\n- Flour: 1 kg\n# B\n- flour: 250 g",
            [Ingredient("Flour", Fraction(5, 4), "kg")],
        ),
        # A single line changes its unit too.
        ("# A\n- a: 1500 g", [Ingredient("a", Fraction(3, 2), "kg")]),
        ("# A\n- a: 0.5 l", [Ingredient("a", 500, "ml")]),
        ("# A\n- a: 0.5 kg", [Ingredient("a", 500, "g")]),
        ("# A\n- a: 2000 ml", [Ingredient("a", 2, "l")]),
        # The exact sum decides: nothing is rounded before.
        ("# A\n- a: 999 g\n- a: 1 g", [Ingredient("a", 1, "kg")]),
        ("# A\n- a: 999.999 g", [Ingredient("a", Fraction(999999, 1000), "g")]),
        ("# A\n- a: 999999/1000000 l", [Ingredient("a", Fraction(999999, 1000), "ml")]),
        # Mass, volume and all other units stay apart.
        (
            "# A\n- a: 1 g\n- a: 1 ml\n- a: 1 mg\n- a: 1 dl\n- a: 1",
            [
                Ingredient("a", 1),
                Ingredient("a", 1, "dl"),
                Ingredient("a", 1, "g"),
                Ingredient("a", 1, "mg"),
                Ingredient("a", 1, "ml"),
            ],
        ),
        # Lines are ordered by the printed unit, not the written one.
        (
            "# A\n- a: 1 jar\n- a: 1000 g\n- b: 0.1 l\n- b: 1 medium",
            [
                Ingredient("a", 1, "jar"),
                Ingredient("a", 1, "kg"),
                Ingredient("b", 1, "medium"),
                Ingredient("b", 100, "ml"),
            ],
        ),
        # The first place gives the spelling, with or without an amount.
        (
            "# A\n- Sea  Salt\n# B\n- sea salt: 1 g\n- SEA SALT: 2",
            [Ingredient("Sea Salt", 2), Ingredient("Sea Salt", 1, "g")],
        ),
        (
            "# A\n- egg: 1\n# B\n- EGG\n- Egg: 1",
            [Ingredient("egg", 2)],
        ),
        ("# A\n- Salt\n- salt", [Ingredient("Salt")]),
        # Lines are ordered by name without regard to letter case, then by unit.
        (
            "# A\n- b\n- a b: 1\n- C: 1\n- a: 1 l\n- a: 1 cup",
            [
                Ingredient("a", 1, "cup"),
                Ingredient("a", 1, "l"),
                Ingredient("a b", 1),
                Ingredient("b"),
                Ingredient("C", 1),
            ],
        ),
    ],
)
def test_shopping_list(text, lines):
    assert shopping_list(parse(text)) == lines
