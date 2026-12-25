from fractions import Fraction

from gathering import gather, gathering_order
from names import Name
from recipes import Ingredient


def test_names_are_compared_in_small_letters_by_unicode_number():
    written = ["äpfel", "Zucker", "oliveoil", "apple", "Olive oil", "Egg 2", "egg"]
    ordered = sorted(map(Name, written), key=gathering_order)
    assert ordered == ["apple", "egg", "Egg 2", "Olive oil", "oliveoil", "Zucker", "äpfel"]
    assert [str(name) for name in ordered][-2:] == ["Zucker", "äpfel"]


def test_same_name_without_unit_first_then_by_unit():
    lines = [("Milk", "ml"), ("milk", "cup"), ("MILK", None), ("egg", "g")]
    assert sorted(lines, key=lambda line: gathering_order(*line)) == [
        ("egg", "g"),
        ("MILK", None),
        ("milk", "cup"),
        ("Milk", "ml"),
    ]


def gathered(*ingredients):
    lines = gather([Ingredient(Name(name), *rest) for name, *rest in ingredients])
    return [(str(line.name), line.amount, line.unit) for line in lines]


def test_amounts_are_added_up_by_name_and_unit():
    assert gathered(
        ("milk", 1, "l"), ("milk", 2), ("Milk", 3, "l"), ("MILK", 4), ("milk", 5, "ml")
    ) == [("milk", 6, None), ("milk", Fraction("4.005"), "l")]


def test_name_without_amount_has_one_line():
    assert gathered(("Salt",), ("salt",)) == [("Salt", None, None)]


def test_line_without_amount_is_left_out_beside_one_with_amount():
    assert gathered(("salt",), ("salt", 2), ("salt",)) == [("salt", 2, None)]
    assert gathered(("egg", 1, "g"), ("egg",)) == [("egg", 1, "g")]


def test_all_lines_are_spelled_as_at_the_first_place():
    assert gathered(("Olive Oil",), ("olive oil", 1, "l"), ("OLIVE OIL", 2)) == [
        ("Olive Oil", 2, None),
        ("Olive Oil", 1, "l"),
    ]
