import pytest

from options import ArgumentError, number_between, read_options

READERS = {"--width": number_between(20, 200), "--other": str}


def message_for(*arguments):
    with pytest.raises(ArgumentError) as raised:
        read_options(arguments, READERS)
    return str(raised.value)


def test_no_arguments_give_no_options():
    assert read_options([], READERS) == {}


@pytest.mark.parametrize("arguments", [
    ("--width", "30", "--other", "--width"),
    ("--other", "--width", "--width", "30"),
])
def test_options_in_any_order_take_the_next_argument(arguments):
    assert read_options(arguments, READERS) == {
        "--width": 30,
        "--other": "--width",
    }


@pytest.mark.parametrize("value", ["20", "99", "200"])
def test_allowed_numbers(value):
    assert read_options(["--width", value], READERS) == {"--width": int(value)}


@pytest.mark.parametrize("value", [
    "0", "12", "19", "201", "1000", "9" * 5000, "030", "00", "+30", "-30",
    " 30", "30 ", "30\n", "3_0", "30.0", "1e2", "abc", "--width",
    "\u0663\u0660", "\uff13\uff10", "\u00b2\u00b2",
])
def test_bad_values(value):
    assert message_for("--width", value) == f"error: bad value: --width: {value}"


def test_empty_value():
    assert message_for("--width", "") == "error: bad value: --width:"


@pytest.mark.parametrize("name", [
    "--foo", "foo", "--width=30", "--Width", "--", "-w",
])
def test_unknown_option(name):
    assert message_for(name, "30") == f"error: unknown option: {name}"


def test_empty_argument_is_an_unknown_option():
    assert message_for("") == "error: unknown option:"


@pytest.mark.parametrize("rest", [(), ("30",), ("bad",)])
def test_option_given_twice_is_reported_before_its_value(rest):
    message = message_for("--width", "30", "--width", *rest)
    assert message == "error: option given twice: --width"


def test_missing_value():
    assert message_for("--width") == "error: missing value: --width"


@pytest.mark.parametrize("arguments, message", [
    (("--width", "1", "--foo"), "error: bad value: --width: 1"),
    (("--foo", "--width", "1"), "error: unknown option: --foo"),
    (("--width", "30", "40"), "error: unknown option: 40"),
])
def test_only_the_leftmost_error_is_reported(arguments, message):
    assert message_for(*arguments) == message
