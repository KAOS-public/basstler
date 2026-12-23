import pytest
from test_main import run


def output(text, *arguments):
    printed, status = run(" ".join(arguments), text)
    assert status == 0
    return printed.splitlines()


def test_buy_units_example():
    text = "# Bread\n- flour: 1 kg\n- flour: 250 g\n- milk: 1/4 l\n- oil: 2 spoon"
    assert run("buy", text) == ("flour: 1.25 kg\nmilk: 250 ml\noil: 2 spoon\n", 0)


@pytest.mark.parametrize(
    "amounts, bought",
    [
        (["1500 g"], ["x: 1.5 kg"]),
        (["0.5 l"], ["x: 500 ml"]),
        (["999 g"], ["x: 999 g"]),
        (["1000 g"], ["x: 1 kg"]),
        (["1000 ml"], ["x: 1 l"]),
        (["400 g", "0.6 kg"], ["x: 1 kg"]),
        (["2/3 l", "1/3 l"], ["x: 1 l"]),
        # The exact sum decides the unit, not the rounded one.
        (["999.999 g"], ["x: 1000 g"]),
        (["0.000001 kg"], ["x: 0.01 g"]),
        # Lines are sorted by the unit that is printed.
        (["1 kg", "1 l", "1 cup"], ["x: 1 cup", "x: 1 kg", "x: 1 l"]),
        (["1 g", "1 ml", "1 h"], ["x: 1 g", "x: 1 h", "x: 1 ml"]),
        (["2000 mg", "1 dl", "1"], ["x: 1", "x: 1 dl", "x: 2000 mg"]),
    ],
)
def test_buy_units(amounts, bought):
    text = "# A\n" + "".join(f"- x: {amount}\n" for amount in amounts)
    assert output(text, "buy") == bought


def test_buy_adds_units_across_recipes():
    text = "# A\n- Flour: 1 kg\n# B\n- flour: 500 g"
    assert output(text, "buy") == ["Flour: 1.5 kg"]


@pytest.mark.parametrize(
    "arguments, lines",
    [
        (["show"], ["# A", "serves: 1", "- x: 1500 g", "- y: 0.5 l"]),
        (["scale", "2"], ["# A", "serves: 2", "- x: 3000 g", "- y: 1 l"]),
    ],
)
def test_other_commands_keep_units(arguments, lines):
    text = "# A\nserves: 1\n- x: 1500 g\n- y: 0.5 l"
    assert output(text, *arguments) == lines


def test_json_keeps_units():
    printed = output("# A\n- x: 1500 g", "json")[0]
    assert '"amount":1500,"unit":"g"' in printed
