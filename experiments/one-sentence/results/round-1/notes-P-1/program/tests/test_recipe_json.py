import json
from fractions import Fraction

import pytest

from recipe_json import write_json
from recipes import Ingredient, Recipe, parse


def test_no_recipes():
    assert write_json([]) == "[]"


@pytest.mark.parametrize(
    "text, written",
    [
        ('say "hi"', r"say \"hi\""),
        ("a\\b", r"a\\b"),
        ('\\"', r"\\\""),
        ("a\tb", r"a\tb"),
        (r"\t", r"\\t"),
        ("é/\r\x00\x0c\x7f\u2028\udce8", "é/\r\x00\x0c\x7f\u2028\udce8"),
    ],
)
def test_every_string_is_escaped(text, written):
    recipe = Recipe(text, [Ingredient(text)], [text])
    assert write_json([recipe]) == (
        f'[{{"title":"{written}","ingredients":[{{"name":"{written}"}}],'
        f'"steps":["{written}"]}}]'
    )


@pytest.mark.parametrize(
    "amount, digits",
    [
        (Fraction(2), "2"),
        (Fraction(10), "10"),
        (Fraction(1, 3), "0.33"),
        (Fraction(1, 200), "0.01"),
        (Fraction(1, 1000), "0.01"),
        (Fraction(10**5000), "1" + "0" * 5000),
    ],
)
def test_amounts_have_the_digits_of_show(amount, digits):
    written = write_json([Recipe("A", [Ingredient("x", amount)])])
    assert f'{{"name":"x","amount":{digits}}}' in written


def test_long_numbers():
    nines = "9" * 5000
    written = write_json(parse(f"# A\nserves: {nines}\ntime: {nines} min"))
    assert f'"serves":{nines},"time":{nines},' in written


def test_result_is_json():
    text = '# "A"\nserves: 2\n- b\\c: 1 kg\n> d\te'
    assert json.loads(write_json(parse(text))) == [
        {
            "title": '"A"',
            "serves": 2,
            "ingredients": [{"name": "b\\c", "amount": 1, "unit": "kg"}],
            "steps": ["d\te"],
        }
    ]
