import pytest
from test_main import assert_output


@pytest.mark.parametrize(
    "written, shown",
    [
        ("90 min", "1 h 30 min"),
        ("120 min", "2 h"),
        ("1 h 5 min", "1 h 5 min"),
        ("45 min", "45 min"),
        ("60 min", "1 h"),
        ("3 h", "3 h"),
        ("1 h 60 min", "2 h"),
        ("2 h 135 min", "4 h 15 min"),
        ("100 h", "100 h"),
        ("1 \t h  \t5\t min", "1 h 5 min"),
        ("1" + "0" * 5000 + " h", "1" + "0" * 5000 + " h"),
    ],
)
def test_show_prints_time_in_hours_and_minutes(written, shown):
    text = f"# Soup\n \ttime \t: \t{written} \t\n"
    assert_output("show", text, f"# Soup\ntime: {shown}\n")


@pytest.mark.parametrize(
    "value",
    [
        "",
        "4",
        "h",
        "min",
        "0 min",
        "0 h",
        "0 h 5 min",
        "1 h 0 min",
        "05 min",
        "01 h",
        "1 h 05 min",
        "-1 min",
        "1.5 h",
        "1/2 h",
        "90min",
        "1h",
        "1 h5 min",
        "1h 5 min",
        "1 h 5min",
        "5 min 1 h",
        "1 h 5",
        "1 h min",
        "1 h 2 h",
        "5 min 5 min",
        "1 hour",
        "1 H",
        "5 mins",
        "1 h, 5 min",
        "\u0663 min",
    ],
)
def test_bad_time(value):
    assert_output("time", f"# Soup\ntime: {value}\n", "line 2: bad value\n", 1)


def test_time_example():
    text = (
        "# Soup\ntime: 90 min\n- water\n# Bread\n> Wait.\n"
        "# Cake\ntime: 45 min\n"
    )
    output = "Soup: 1 h 30 min\nCake: 45 min\ntotal: 2 h 15 min\n"
    assert_output("time", text, output)


def test_time_of_one_recipe_has_a_total():
    assert_output("time", "# Soup\ntime: 2 h\n", "Soup: 2 h\ntotal: 2 h\n")


def test_total_is_not_turned_into_days():
    text = "# A\ntime: 23 h 30 min\n# B\ntime: 30 h 30 min\n"
    output = "A: 23 h 30 min\nB: 30 h 30 min\ntotal: 54 h\n"
    assert_output("time", text, output)


@pytest.mark.parametrize("text", ["", "# Soup\nserves: 2\n- salt\n# Bread\n"])
def test_time_without_any_time(text):
    assert_output("time", text, "nothing\n")


def test_show_keeps_the_order_of_information_lines():
    text = "# A\ntime: 5 min\nserves: 2\n# B\nserves: 2\ntime: 5 min\n"
    output = "# A\ntime: 5 min\nserves: 2\n\n# B\nserves: 2\ntime: 5 min\n"
    assert_output("show", text, output)


def test_scale_keeps_the_time():
    text = "# Soup\ntime: 90 min\nserves: 2\n- egg: 1\n"
    output = "# Soup\ntime: 1 h 30 min\nserves: 4\n- egg: 2\n"
    assert_output("scale 4", text, output)


@pytest.mark.parametrize(
    "command, output", [("check", "ok\n"), ("buy", "salt\n"), ("names", "salt\n")]
)
def test_other_commands_accept_time(command, output):
    assert_output(command, "# Soup\ntime: 5 min\n- salt\n", output)
