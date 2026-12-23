import pytest

from durations import Duration, read_duration
from errors import RecipeError
from main import COMMANDS, scale, show, times
from recipes import parse


@pytest.mark.parametrize(
    "written, printed",
    [
        ("1 min", "1 min"),
        ("59 min", "59 min"),
        ("60 min", "1 h"),
        ("90 min", "1 h 30 min"),
        ("120 min", "2 h"),
        ("2 h", "2 h"),
        ("1 h 5 min", "1 h 5 min"),
        ("1 h 60 min", "2 h"),
        ("1 h 135 min", "3 h 15 min"),
        ("100 h", "100 h"),
        ("2 \t h \t 3  min", "2 h 3 min"),
    ],
)
def test_time_is_printed_in_hours_and_minutes(written, printed):
    assert show(parse(f"# A\ntime: {written}")) == ["# A", f"time: {printed}"]


@pytest.mark.parametrize(
    "value",
    [
        "",
        "5",
        "min",
        "h",
        "0 min",
        "0 h",
        "1 h 0 min",
        "0 h 5 min",
        "05 min",
        "01 h",
        "1 h 05 min",
        "1.5 h",
        "1/2 h",
        "-1 min",
        "90min",
        "1h",
        "1 h5 min",
        "1 h 5",
        "5 min 1 h",
        "1 h 2 h",
        "1 min 2 min",
        "1 H",
        "5 mins",
        "1 hour",
        "1 d",
        "\u0663 min",
        "1\u00a0min",
    ],
)
def test_wrong_time(value):
    assert read_duration(value) is None
    with pytest.raises(RecipeError) as error:
        parse(f"# A\ntime: {value}")
    assert str(error.value) == "line 2: bad value"


def test_time_given_twice():
    with pytest.raises(RecipeError) as error:
        parse("# A\ntime: 1 h\ntime: 1 h")
    assert str(error.value) == "line 3: given twice"


def test_time_lists_timed_recipes_in_text_order_and_the_sum():
    text = "# Soup\ntime: 90 min\n# Tea\n# Cake\nserves: 2\ntime: 45 min"
    assert times(parse(text)) == [
        "Soup: 1 h 30 min",
        "Cake: 45 min",
        "total: 2 h 15 min",
    ]


def test_total_is_not_turned_into_days():
    assert times(parse("# A\ntime: 30 h"))[-1] == "total: 30 h"


@pytest.mark.parametrize("text", ["", "# Soup\n- water"])
def test_no_times_give_no_lines(text):
    assert times(parse(text)) == []


def test_scale_keeps_the_time():
    recipes = parse("# A\ntime: 90 min\nserves: 1")
    assert scale(recipes, 3) == ["# A", "time: 1 h 30 min", "serves: 3"]


def test_time_command_takes_no_arguments():
    assert COMMANDS["time"].argument_readers == ()


def test_very_long_number_of_minutes_is_a_duration():
    assert read_duration("6" + "0" * 100 + " min") == Duration(6 * 10**100)
