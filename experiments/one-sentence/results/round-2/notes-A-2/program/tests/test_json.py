import json

import pytest
from test_main import assert_output, run_main


def test_json_example():
    text = "# Soup\nserves: 4\ntime: 90 min\n- water: 1.5 l\n- salt\n> Boil it.\n"
    output = (
        '[{"title":"Soup","serves":4,"time":90,"ingredients":'
        '[{"name":"water","amount":1.5,"unit":"l"},{"name":"salt"}],'
        '"steps":["Boil it."]}]\n'
    )
    assert_output("json", text, output)


@pytest.mark.parametrize("text", ["", " \t\n\n"])
def test_json_without_recipes(text):
    assert_output("json", text, "[]\n")


def test_json_of_bare_recipes_in_text_order():
    output = (
        '[{"title":"B","ingredients":[],"steps":[]},'
        '{"title":"A","ingredients":[],"steps":[]}]\n'
    )
    assert_output("json", "# B\n# A\n", output)


def test_json_keys_have_a_fixed_order():
    text = "# A\ntime: 1 h\nserves: 2\n> Wait.\n- egg\n"
    output = (
        '[{"title":"A","serves":2,"time":60,'
        '"ingredients":[{"name":"egg"}],"steps":["Wait."]}]\n'
    )
    assert_output("json", text, output)


@pytest.mark.parametrize(
    "written, amount",
    [
        ("3", "3"),
        ("2.00", "2"),
        ("1 1/2", "1.5"),
        ("2/3", "0.67"),
        ("0.001", "0.01"),
        ("1" + "0" * 5000, "1" + "0" * 5000),
        ("12345678901234567890.25", "12345678901234567890.25"),
    ],
)
def test_json_amounts_have_the_digits_of_show(written, amount):
    output = (
        '[{"title":"A","ingredients":[{"name":"x","amount":'
        + amount
        + '}],"steps":[]}]\n'
    )
    assert_output("json", f"# A\n- x: {written}\n", output)


def test_json_escapes_strings():
    text = '#  A  "b" \\c\n- d\t\te "f": 1\n> g\th \\t "i"\n'
    output = (
        '[{"title":"A \\"b\\" \\\\c",'
        '"ingredients":[{"name":"d e \\"f\\"","amount":1}],'
        '"steps":["g\\th \\\\t \\"i\\""]}]\n'
    )
    assert_output("json", text, output)
    recipe = json.loads(run_main(["json"], text.encode()).stdout)[0]
    assert recipe["steps"] == ['g\th \\t "i"']


def test_json_keeps_other_characters():
    text = "# Crème\n> a\rb\x01/\u2028é\n"
    output = '[{"title":"Crème","ingredients":[],"steps":["a\rb\x01/\u2028é"]}]\n'
    assert_output("json", text, output)


def test_json_passes_other_bytes_through():
    output = b'[{"title":"\xff","ingredients":[],"steps":[]}]\n'
    assert run_main(["json"], b"# \xff\n").stdout == output
