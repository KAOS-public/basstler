import json

import pytest
from test_main import run


def test_json_example():
    text = "# Soup\ntime: 1 h 30 min\nserves: 4\n- water: 1 1/2 l\n- salt\n> Boil it."
    printed = (
        '[{"title":"Soup","serves":4,"time":90,"ingredients":'
        '[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],'
        '"steps":["Boil it."]}]\n'
    )
    assert run("json", text) == (printed, 0)


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_json_without_recipes(text):
    assert run("json", text) == ("[]\n", 0)


def test_json_of_several_bare_recipes():
    printed = (
        '[{"title":"Soup","ingredients":[],"steps":[]},'
        '{"title":"Tea","ingredients":[],"steps":[]}]\n'
    )
    assert run("json", "# Soup\n# Tea") == (printed, 0)


@pytest.mark.parametrize(
    "written, number",
    [
        ("3", "3"),
        ("2.00", "2"),
        ("2/3", "0.67"),
        ("0.001", "0.01"),
        ("9" * 5000 + " 1/2", "9" * 5000 + ".5"),
    ],
)
def test_json_amount_has_the_digits_of_show(written, number):
    printed = (
        '[{"title":"Soup","ingredients":'
        f'[{{"name":"milk","amount":{number}}}],"steps":[]}}]\n'
    )
    assert run("json", f"# Soup\n- milk: {written}") == (printed, 0)


def test_json_long_whole_numbers():
    digits = "9" * 5000
    printed = f'[{{"title":"Soup","serves":{digits},"ingredients":[],"steps":[]}}]\n'
    assert run("json", f"# Soup\nserves: {digits}") == (printed, 0)


def test_json_escapes_only_quote_backslash_and_tab():
    text = '# a "b" \\ é\n- c\\"\u00a0\n> d\te \x01\f/\u2028'
    printed = (
        '[{"title":"a \\"b\\" \\\\ é","ingredients":[{"name":"c\\\\\\"\u00a0"}],'
        '"steps":["d\\te \x01\f/\u2028"]}]\n'
    )
    assert run("json", text) == (printed, 0)


def test_json_can_be_read_back():
    text = '# "Soup"\n- a\\b\n> x\ty'
    expected = [
        {"title": '"Soup"', "ingredients": [{"name": "a\\b"}], "steps": ["x\ty"]}
    ]
    assert json.loads(run("json", text)[0]) == expected
