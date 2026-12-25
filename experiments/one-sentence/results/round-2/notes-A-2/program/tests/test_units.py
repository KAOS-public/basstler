import pytest

from test_main import assert_output


def test_buy_adds_units_that_belong_together():
    text = "# Bread\n- flour: 1 kg\n- flour: 250 g\n- milk: 1/4 l\n- oil: 2 spoon\n"
    assert_output("buy", text, "flour: 1.25 kg\nmilk: 250 ml\noil: 2 spoon\n")


@pytest.mark.parametrize(
    "amounts, total",
    [
        (["1500 g"], "1.5 kg"),
        (["0.5 l"], "500 ml"),
        (["999 g"], "999 g"),
        (["1000 g"], "1 kg"),
        (["1000 ml"], "1 l"),
        (["1 kg"], "1 kg"),
        (["400 ml", "0.6 l"], "1 l"),
        (["1/3 kg", "2/3 kg"], "1 kg"),
        # The exact sum decides the unit, not the rounded one.
        (["999.999 g"], "1000 g"),
        (["0.000001 kg"], "0.01 g"),
    ],
)
def test_buy_chooses_the_unit_by_the_sum(amounts, total):
    text = "# A\n" + "".join(f"- x: {amount}\n" for amount in amounts)
    assert_output("buy", text, f"x: {total}\n")


def test_buy_keeps_all_other_units_apart():
    text = "# A\n- x: 1 kg\n- x: 1 l\n- x: 1\n- x: 1 mg\n- x: 1 cl\n- x: 1 cup\n"
    output = "x: 1\nx: 1 cl\nx: 1 cup\nx: 1 kg\nx: 1 l\nx: 1 mg\n"
    assert_output("buy", text, output)


def test_buy_sorts_by_the_printed_unit():
    # As written, or in small units, the lines would stand in another order.
    text = "# A\n- x: 1000 g\n- x: 1 jar\n- y: 0.5 l\n- y: 1 mm\n"
    assert_output("buy", text, "x: 1 jar\nx: 1 kg\ny: 500 ml\ny: 1 mm\n")


@pytest.mark.parametrize("command", ["show", "scale 1"])
def test_other_commands_keep_the_units_of_the_text(command):
    text = "# A\nserves: 1\n- x: 1500 g\n- x: 0.5 l\n"
    assert_output(command, text, text)


def test_json_keeps_the_units_of_the_text():
    output = (
        '[{"title":"A","ingredients":[{"name":"x","amount":1500,"unit":"g"}],'
        '"steps":[]}]\n'
    )
    assert_output("json", "# A\n- x: 1500 g\n", output)
