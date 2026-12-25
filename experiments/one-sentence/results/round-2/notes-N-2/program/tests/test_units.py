"""buy adds up g with kg and ml with l; the other commands keep the units."""
import pytest

from test_main import call, run


def recipe(*ingredients):
    return ("# A\n" + "".join(f"- {one}\n" for one in ingredients)).encode()


def printed(*lines):
    return "".join(f"{line}\n" for line in lines).encode(), 0


def test_buy_example():
    text = b"# Bread\n- flour: 1 kg\n- flour: 250 g\n- milk: 1/4 l\n- oil: 2 spoon\n"
    assert run("buy", text) == printed("flour: 1.25 kg", "milk: 250 ml", "oil: 2 spoon")


@pytest.mark.parametrize(
    "written, bought",
    [
        ("1500 g", "1.5 kg"),
        ("0.5 l", "500 ml"),
        ("999 g", "999 g"),
        ("1000 g", "1 kg"),
        ("1000 ml", "1 l"),
        ("1 kg", "1 kg"),
        # The exact sum decides, not the rounded one.
        ("999.999 ml", "1000 ml"),
        ("0.000001 kg", "0.01 g"),
        ("2000 mg", "2000 mg"),
    ],
)
def test_buy_chooses_the_unit_of_a_single_line(written, bought):
    assert run("buy", recipe(f"x: {written}")) == printed(f"x: {bought}")


def test_buy_adds_across_recipes_and_spellings():
    text = b"# A\n- Milk: 1/2 l\n# B\n- milk: 500 ml\n"
    assert run("buy", text) == printed("Milk: 1 l")


def test_buy_keeps_other_units_apart():
    text = recipe("x: 1 kg", "x: 1 l", "x: 2", "x: 3 cup", "x: 1 g", "x: 1 ml")
    assert run("buy", text) == printed("x: 2", "x: 3 cup", "x: 1 kg", "x: 1 l")


@pytest.mark.parametrize(
    "ingredients, lines",
    [
        (["x: 1 kg", "x: 1 mg"], ["x: 1 kg", "x: 1 mg"]),
        (["x: 0.001 kg", "x: 1 mg"], ["x: 1 g", "x: 1 mg"]),
        (["x: 1000 g", "x: 1 jar"], ["x: 1 jar", "x: 1 kg"]),
        (["x: 0.5 l", "x: 1 mg"], ["x: 1 mg", "x: 500 ml"]),
    ],
)
def test_buy_sorts_by_the_printed_unit(ingredients, lines):
    assert run("buy", recipe(*ingredients)) == printed(*lines)


def test_buy_all_adds_optional_amounts_in_the_other_unit():
    text = recipe("x: 900 g", "x: 0.1 kg ?")
    assert run("buy", text) == printed("x: 900 g")
    assert call(["buy", "--all"], text) == printed("x: 1 kg")


@pytest.mark.parametrize("arguments", [["show"], ["scale", "1"]])
def test_other_commands_keep_the_units(arguments):
    text = b"# A\nserves: 1\n- x: 1500 g\n- y: 0.5 l\n"
    assert call(arguments, text) == (text, 0)


def test_json_keeps_the_units():
    output, code = run("json", recipe("x: 1500 g"))
    assert b'"amount":1500,"unit":"g"' in output and code == 0
