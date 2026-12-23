import pytest

from test_main import assert_prints, run


@pytest.mark.parametrize(
    "lines, bought",
    [
        # The example of the requirement.
        (
            ["flour: 1 kg", "flour: 250 g", "milk: 1/4 l", "oil: 2 spoon"],
            ["flour: 1.25 kg", "milk: 250 ml", "oil: 2 spoon"],
        ),
        (["x: 1 l", "x: 500 ml"], ["x: 1.5 l"]),
        # A single line gets the fitting unit too.
        (["x: 1500 g"], ["x: 1.5 kg"]),
        (["x: 0.5 l"], ["x: 500 ml"]),
        (["x: 0.5 kg"], ["x: 500 g"]),
        (["x: 2000 ml"], ["x: 2 l"]),
        # The large unit from exactly 1000 on.
        (["x: 999 g", "x: 1 g"], ["x: 1 kg"]),
        (["x: 999 ml"], ["x: 999 ml"]),
        # The exact sum decides, not the rounded one.
        (["x: 999.999 g"], ["x: 1000 g"]),
        (["x: 1/3 kg", "x: 2/3 kg"], ["x: 1 kg"]),
        (["x: 0.000001 kg"], ["x: 0.01 g"]),
        # Weight, volume, other units and no unit stay apart.
        (
            ["x: 1 kg", "x: 1 l", "x: 1", "x: 1 mg", "x: 1 cl"],
            ["x: 1", "x: 1 cl", "x: 1 kg", "x: 1 l", "x: 1 mg"],
        ),
        # The order follows the printed unit, not the one of the text.
        (["x: 1000 g", "x: 1 jar"], ["x: 1 jar", "x: 1 kg"]),
        (["x: 0.001 kg", "x: 1 jar"], ["x: 1 g", "x: 1 jar"]),
        (["x: 1 l", "x: 1 kg", "x: 1 lb"], ["x: 1 kg", "x: 1 l", "x: 1 lb"]),
        (["x: 0.5 l", "x: 2 kg", "x: 1 los"], ["x: 2 kg", "x: 1 los", "x: 500 ml"]),
        # Different ingredients are not added up.
        (["x: 1 kg", "y: 1 g"], ["x: 1 kg", "y: 1 g"]),
    ],
)
def test_buy_adds_units_that_belong_together(lines, bought):
    text = "# A\n" + "".join(f"- {line}\n" for line in lines)
    assert_prints(text, "buy", "".join(f"{line}\n" for line in bought))


@pytest.mark.parametrize(
    "command, output",
    [
        ("show", "# A\n- x: 1500 g\n- y: 0.5 l\n"),
        (
            "json",
            '[{"title":"A","ingredients":[{"name":"x","amount":1500,"unit":"g"},'
            '{"name":"y","amount":0.5,"unit":"l"}],"steps":[]}]\n',
        ),
    ],
)
def test_other_commands_keep_the_units(command, output):
    assert_prints("# A\n- x: 1500 g\n- y: 1/2 l\n", command, output)


def test_scale_keeps_the_units():
    result = run("# A\nserves: 1\n- x: 750 g\n", "scale", "2")
    assert result.stdout == b"# A\nserves: 2\n- x: 1500 g\n"
