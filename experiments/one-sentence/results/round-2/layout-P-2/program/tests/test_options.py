import pytest

from render import render
from test_render import run

TEXT = "x" * 500


@pytest.mark.parametrize("width", [20, 21, 60, 99, 100, 199, 200])
def test_width_sets_width_of_output(width):
    result = run(["render", "--width", str(width)], TEXT)
    assert result.returncode == 0
    assert result.stdout.decode() == render(TEXT, width)
    assert max(map(len, result.stdout.splitlines())) == width


def test_width_is_60_without_option():
    assert run(["render"], "x" * 61).stdout == b"x" * 59 + b"-\nxx\n"


def test_words_fill_the_chosen_width_exactly():
    text = "a" * 10 + " " + "b" * 9
    assert render(text, 20) == text + "\n"
    assert render(text + "b", 20) == "a" * 10 + "\n" + "b" * 10 + "\n"


@pytest.mark.parametrize("arguments, message", [
    (["--foo"], "unknown option: --foo"),
    (["foo"], "unknown option: foo"),
    ([""], "unknown option: "),
    (["--width=30"], "unknown option: --width=30"),
    (["--width"], "missing value: --width"),
    (["--width", "30", "--width"], "option given twice: --width"),
    (["--width", "30", "--width", "x"], "option given twice: --width"),
    (["--width", "30", "40"], "unknown option: 40"),
    (["--width", "x", "--foo"], "bad value: --width: x"),
    (["--width", "x", "--width"], "bad value: --width: x"),
    (["--foo", "--width", "x"], "unknown option: --foo"),
    (["--width", "--width"], "bad value: --width: --width"),
    (["--width", "--foo"], "bad value: --width: --foo"),
    (["--width", ""], "bad value: --width:"),
    (["a\nb"], "unknown option: a\\nb"),
    (["--width", "30\n"], "bad value: --width: 30\\n"),
])
def test_wrong_arguments(arguments, message):
    result = run(["render", *arguments], "text")
    assert result.returncode == 2
    assert result.stdout == f"error: {message}\n".encode()
    assert result.stderr == b""


@pytest.mark.parametrize("value", [
    "0", "12", "19", "201", "1000", "020", "0020", "+30", "-30", " 30",
    "30 ", "3_0", "30.0", "0x20", "³0", "３０", "9" * 5000,
])
def test_bad_width(value):
    result = run(["render", "--width", value], "text")
    expected = f"error: bad value: --width: {value}\n".encode()
    assert (result.returncode, result.stdout) == (2, expected)


def test_argument_that_is_not_valid_text_is_shown_as_given():
    result = run(["render", "--width", b"\xff"])
    expected = b"error: bad value: --width: \xff\n"
    assert (result.returncode, result.stdout) == (2, expected)


@pytest.mark.parametrize("arguments", [
    ["--width", "30"], ["print", "--width"], ["--foo", "render"],
])
def test_command_is_checked_first(arguments):
    result = run(arguments)
    assert (result.returncode, result.stdout) == (2, b"error: usage\n")
