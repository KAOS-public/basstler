import json

import pytest

from json_text import recipes_json
from recipes import parse
from test_main import assert_prints


@pytest.mark.parametrize("text", ["", "\n \t\n"])
def test_no_recipes_give_an_empty_array(text):
    assert_prints(text, "json", "[]\n")


def test_the_example_of_the_requirement():
    text = (
        "# Soup\ntime: 1 h 30 min\nserves: 4\n"
        "- water: 1 1/2 l\n- salt\n> Boil it.\n"
    )
    assert_prints(
        text,
        "json",
        '[{"title":"Soup","serves":4,"time":90,"ingredients":'
        '[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],'
        '"steps":["Boil it."]}]\n',
    )


def test_recipes_keep_their_order_and_have_empty_lists():
    assert recipes_json(parse("# B\n# A\n- egg: 2")) == (
        '[{"title":"B","ingredients":[],"steps":[]},'
        '{"title":"A","ingredients":[{"name":"egg","amount":2}],"steps":[]}]'
    )


@pytest.mark.parametrize(
    "written, printed",
    [
        ("2.50", "2.5"),
        ("1/3", "0.33"),
        ("0.001", "0.01"),
        ("100", "100"),
        ("12345678901234567890.125", "12345678901234567890.13"),
    ],
)
def test_amounts_have_the_digits_of_show(written, printed):
    result = recipes_json(parse(f"# A\n- x: {written}"))
    assert f'{{"name":"x","amount":{printed}}}' in result


def test_strings_are_escaped():
    text = '# A "b" \\c\n- d\\"  e\n> f\tg  "h" \\n'
    assert recipes_json(parse(text)) == (
        r'[{"title":"A \"b\" \\c","ingredients":[{"name":"d\\\" e"}],'
        r'"steps":["f\tg  \"h\" \\n"]}]'
    )


def test_other_characters_stay_as_they_are():
    step = "é / \f \x01 \x7f \u2028 😀"
    assert_prints(
        f"# Crème\n> {step}",
        "json",
        f'[{{"title":"Crème","ingredients":[],"steps":["{step}"]}}]\n',
    )


def test_output_can_be_read_as_json():
    text = '# "A"\nserves: 2\ntime: 2 h\n- x: 1/8 g\n> a\\\tb'
    assert json.loads(recipes_json(parse(text))) == [
        {
            "title": '"A"',
            "serves": 2,
            "time": 120,
            "ingredients": [{"name": "x", "amount": 0.13, "unit": "g"}],
            "steps": ["a\\\tb"],
        }
    ]
