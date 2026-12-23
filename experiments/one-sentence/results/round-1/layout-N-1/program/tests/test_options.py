import pytest

from options import ArgumentError, number, parse_options

KNOWN = {"--width": number(20, 200), "--other": number(0, 9)}


def error_of(*arguments):
    with pytest.raises(ArgumentError) as caught:
        parse_options(arguments, KNOWN)
    return str(caught.value)


@pytest.mark.parametrize("arguments", [
    ("--width", "20", "--other", "0"), ("--other", "0", "--width", "20"),
])
def test_reads_options_in_any_order(arguments):
    assert parse_options(arguments, KNOWN) == {"width": 20, "other": 0}


@pytest.mark.parametrize("text", ["20", "60", "200"])
def test_accepts_a_number_in_range(text):
    assert parse_options(["--width", text], KNOWN) == {"width": int(text)}


@pytest.mark.parametrize("text", [
    "19", "201", "0", "060", "+60", "-60", " 60", "60 ", "60\n", "6_0",
    "60.0", "x", "\u0666\u0660", "9" * 5000, "--other",
])
def test_rejects_any_other_value(text):
    assert error_of("--width", text) == f"error: bad value: --width: {text}"


def test_shows_no_space_after_the_colon_for_an_empty_value():
    assert error_of("--width", "") == "error: bad value: --width:"


@pytest.mark.parametrize("name", ["--foo", "foo", "--width=30", "width", ""])
def test_unknown_option(name):
    assert error_of(name, "30") == f"error: unknown option: {name}"


@pytest.mark.parametrize("rest", [(), ("x",), ("30",)])
def test_given_twice_comes_before_the_value_checks(rest):
    message = error_of("--width", "30", "--width", *rest)
    assert message == "error: option given twice: --width"


def test_missing_value():
    assert error_of("--width") == "error: missing value: --width"


@pytest.mark.parametrize("arguments, message", [
    (("--width", "1", "--foo"), "error: bad value: --width: 1"),
    (("--foo", "--width", "1"), "error: unknown option: --foo"),
])
def test_reports_only_the_first_error(arguments, message):
    assert error_of(*arguments) == message
