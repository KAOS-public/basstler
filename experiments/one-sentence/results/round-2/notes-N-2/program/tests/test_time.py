import pytest

from test_main import call, run
from times import format_time, read_time


@pytest.mark.parametrize(
    "written, minutes",
    [
        ("1 min", 1),
        ("90 min", 90),
        ("2 h", 120),
        ("1 h 5 min", 65),
        ("1 \t h\t\t75  min", 135),
    ],
)
def test_read_time(written, minutes):
    assert read_time(written) == minutes


@pytest.mark.parametrize(
    "written",
    ["", "5", "h", "min", "0 min", "0 h", "05 min", "1 h 0 min", "01 h", "90min",
     "1h", "1 h5 min", "1 h 5min", "1h 5 min", "1 h 5", "5 min 1 h", "1 h 1 h",
     "1 min 1 min", "1.5 h", "1/2 h", "-1 min", "1 H", "1 Min", "1 hour",
     "2 mins", "1 d", "1\u00a0h", "\u0663 min"],
)
def test_not_a_time(written):
    assert read_time(written) is None
    result = run("check", f"# A\ntime: {written}\n".encode())
    assert result == (b"line 2: bad value\n", 1)


@pytest.mark.parametrize(
    "minutes, printed",
    [
        (1, "1 min"),
        (59, "59 min"),
        (60, "1 h"),
        (90, "1 h 30 min"),
        (120, "2 h"),
        (65, "1 h 5 min"),
        (6000, "100 h"),
    ],
)
def test_format_time(minutes, printed):
    assert format_time(minutes) == printed


def test_show_and_scale_print_hours_and_minutes():
    text = b"# Soup\ntime:90 min\nserves: 1\n- x: 1\n"
    shown = b"# Soup\ntime: 1 h 30 min\nserves: 1\n- x: 1\n"
    scaled = b"# Soup\ntime: 1 h 30 min\nserves: 2\n- x: 2\n"
    assert run("show", text) == (shown, 0)
    assert run("show", shown) == (shown, 0)
    assert call(["scale", "2"], text) == (scaled, 0)


def test_time_lists_recipes_in_text_order_with_the_sum():
    text = b"# Soup\ntime: 90 min\n# Tea\n# Apple \t Cake\ntime: 45 min\n"
    output = b"Soup: 1 h 30 min\nApple Cake: 45 min\ntotal: 2 h 15 min\n"
    assert run("time", text) == (output, 0)


def test_time_of_a_single_recipe_has_a_total():
    assert run("time", b"# A\ntime: 2 h") == (b"A: 2 h\ntotal: 2 h\n", 0)


def test_time_with_very_long_numbers():
    number = "9" * 5000
    output = f"A: {number} h\ntotal: {number} h\n".encode()
    assert run("time", f"# A\ntime: {number} h".encode()) == (output, 0)


@pytest.mark.parametrize("text", [b"", b"# Tea\n# Toast\nserves: 1\n"])
def test_time_without_times(text):
    assert run("time", text) == (b"nothing\n", 0)


@pytest.mark.parametrize(
    "text, message",
    [
        ("time: 1 h", "line 1: no recipe yet"),
        ("# A\n- salt\ntime: 1 h", "line 3: too late"),
        ("# A\ntime: 1 h\ntime: 1 h", "line 3: given twice"),
        ("# A\ntime:", "line 2: bad value"),
    ],
)
def test_wrong_time_line(text, message):
    assert run("time", text.encode()) == (f"{message}\n".encode(), 1)


def test_time_takes_no_argument():
    assert call(["time", "x"], b"wrong") == (b"usage: too many arguments\n", 2)
