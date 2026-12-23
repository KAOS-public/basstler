import pytest

from test_plan import outcome


@pytest.mark.parametrize("text, arguments, expected", [
    ("build 1h\npaint 45 build\n", ["plan", "--clock", "22:30"],
     "22:30 23:30 build\n23:30 00:15+1 paint\n"),
    # The first midnight after the start, and the last minute before it.
    ("a 1\nb 1\n", ["plan", "--clock", "23:58"],
     "23:58 23:59 a\n23:59 00:00+1 b\n"),
    ("a 1\n", ["plan", "--clock", "00:00"], "00:00 00:01 a\n"),
    ("a 1\n", ["plan", "--clock", "23:59"], "23:59 00:00+1 a\n"),
    # Two dates later.
    ("a 1 after=2085\n", ["plan", "--clock", "22:30"],
     "09:15+2 09:16+2 a\n"),
    # Many days later.
    ("a 99999\n", ["plan", "--clock", "00:00"], "00:00 10:39+69 a\n"),
    ("a 90\n", ["plan", "--workers", "2", "--clock", "09:05"],
     "09:05 10:35 a 1\n"),
    ("a 90\n", ["plan", "--clock", "09:05", "--workers", "2"],
     "09:05 10:35 a 1\n"),
    # Only the end is a point in time; work, busy and idle are lengths.
    ("build 1h\npaint 45 build\n",
     ["summary", "--clock", "23:00", "--workers", "2"],
     "jobs 2\nend 00:45+1\nwork 105\n"
     "worker 1 busy 105 idle 0\nworker 2 busy 0 idle 105\nlate 0\n"),
    ("", ["summary", "--clock", "07:00"],
     "jobs 0\nend 07:00\nwork 0\nworker 1 busy 0 idle 0\nlate 0\n"),
    ("", ["plan", "--clock", "07:00"], ""),
])
def test_clock(text, arguments, expected):
    assert outcome(text, *arguments) == (0, expected, "")


@pytest.mark.parametrize("word", [
    "", "7:00", "07:0", "007:00", "07:000", "0700", "07.00", "7h", "420",
    "24:00", "23:60", "99:99", "-1:00", "+1:00", " 07:00", "07:00 ",
    "07:00\n", "07:00+1", "07:00:00", "\u0660\u0667:00",
])
@pytest.mark.parametrize("command", ["plan", "summary"])
def test_bad_clock(command, word):
    assert outcome("a 1\n", command, "--clock", word) == (
        2, "", "error: bad value for --clock\n")


@pytest.mark.parametrize("arguments, fault", [
    (["--clock"], "missing value for --clock"),
    (["--clock", "07:00", "--clock"], "repeated option --clock"),
    (["--Clock", "07:00"], "unknown option --Clock"),
])
def test_faulty_clock_option(arguments, fault):
    assert outcome("a 1\n", "plan", *arguments) == (2, "", f"error: {fault}\n")


def test_errors_quote_words_as_written():
    assert outcome("a 1 after=x\n", "plan", "--clock", "07:00") == (
        1, "", "error: line 1: bad setting after=x\n")
