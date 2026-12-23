import pytest
from test_information import COMMANDS, run


@pytest.mark.parametrize(
    "written, printed",
    [
        ("1 min", "1 min"),
        ("45 min", "45 min"),
        ("59 min", "59 min"),
        ("60 min", "1 h"),
        ("90 min", "1 h 30 min"),
        ("120 min", "2 h"),
        ("2 h", "2 h"),
        ("1 h 5 min", "1 h 5 min"),
        ("1 h 60 min", "2 h"),
        ("1 h 135 min", "3 h 15 min"),
        ("100 h", "100 h"),
        ("1 \t h\t\t30  min", "1 h 30 min"),
        ("9" * 5000 + " h", "9" * 5000 + " h"),
    ],
)
def test_show_time(written, printed):
    shown = f"# Soup\ntime: {printed}\n"
    assert run("show", f"# Soup\ntime: {written}") == (shown, 0)
    assert run("show", shown) == (shown, 0)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    "value",
    [
        "",
        "4",
        "h",
        "min",
        "0 min",
        "0 h",
        "1 h 0 min",
        "0 h 5 min",
        "05 min",
        "01 h",
        "1 h 05 min",
        "1h",
        "5min",
        "1 h30 min",
        "1 h 30min",
        "1h 30 min",
        "1.5 h",
        "1/2 h",
        "-1 min",
        "30 min 1 h",
        "1 h 30",
        "1 h 2 h",
        "1 min 2 min",
        "5 mins",
        "1 hour",
        "1 H",
        "5 MIN",
        "1 h, 5 min",
        "1\u00a0h",
        "\u0663 min",
        "1 d",
    ],
)
def test_bad_time(command, value):
    text = f"# Soup\ntime: {value}"
    assert run(command, text) == ("line 2: bad value\n", 1)


def test_time_given_twice():
    text = "# Soup\ntime: 1 h\ntime: 1 h"
    assert run("time", text) == ("line 3: given twice\n", 1)


def test_time_too_late():
    text = "# Soup\n- salt\ntime: 1 h"
    assert run("time", text) == ("line 3: too late\n", 1)


def test_time_example():
    text = "# Soup\ntime: 90 min\n# Bread\n- flour\n# Cake\nserves: 2\ntime: 45 min"
    printed = "Soup: 1 h 30 min\nCake: 45 min\ntotal: 2 h 15 min\n"
    assert run("time", text) == (printed, 0)


def test_time_of_one_recipe_has_a_total():
    printed = "Soup: 2 h\ntotal: 2 h\n"
    assert run("time", "# Soup\ntime: 120 min") == (printed, 0)


def test_hours_are_not_turned_into_days():
    text = "# A\ntime: 20 h\n# B\ntime: 30 h"
    assert run("time", text) == ("A: 20 h\nB: 30 h\ntotal: 50 h\n", 0)


@pytest.mark.parametrize("text", ["", "# Soup", "# Soup\nserves: 2\n# Tea"])
def test_time_without_times(text):
    assert run("time", text) == ("nothing\n", 0)


def test_scale_keeps_time_and_order_of_information():
    text = "# Soup\ntime: 90 min\nserves: 2\n- water: 1 l"
    shown = "# Soup\ntime: 1 h 30 min\nserves: 4\n- water: 2 l\n"
    assert run("scale 4", text) == (shown, 0)
