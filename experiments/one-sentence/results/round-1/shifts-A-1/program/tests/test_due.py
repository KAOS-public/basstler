import pytest

from test_plan import outcome

EXAMPLE = "build 50 due=50\npaint 20 build due=1h\n"


@pytest.mark.parametrize("text, arguments, expected", [
    (EXAMPLE, ["--workers", "1"], "0 50 build 1\n50 70 paint 1 late 10\n"),
    # Without the option no worker is shown.
    (EXAMPLE, [], "0 50 build\n50 70 paint late 10\n"),
    ("a 1 due=0\n", [], "0 1 a late 1\n"),
    ("a 5 due=4\n", [], "0 5 a late 1\n"),
    ("a 5 due=5\n", [], "0 5 a\n"),
    ("a 5 due=99999\n", [], "0 5 a\n"),
    ("a 99999 after=99999 due=0\n", [], "99999 199998 a late 199998\n"),
    # The due time has no influence on the plan.
    ("a 10\nb 1 due=1\n", [], "0 10 a\n10 11 b late 10\n"),
    # Points in time follow the clock; the minutes late stay a length.
    ("a 2h due=30m\n", ["--clock", "23:00"], "23:00 01:00+1 a late 90\n"),
])
def test_late_in_plan(text, arguments, expected):
    assert outcome(text, "plan", *arguments) == (0, expected, "")


@pytest.mark.parametrize("text, count", [
    (EXAMPLE, 1),
    ("a 5 due=5\n", 0),
    ("a 5 due=1\nb 5 due=1\nc 5\n", 2),
    ("", 0),
])
def test_late_in_summary(text, count):
    code, output, errors = outcome(text, "summary")
    assert (code, errors) == (0, "")
    assert output.endswith(f"\nlate {count}\n")


@pytest.mark.parametrize("text, fault", [
    ("a 1 due=\n", "bad setting due="),
    ("a 1 due=100000\n", "bad setting due=100000"),
    ("a 1 due=-1\n", "bad setting due=-1"),
    ("a 1 due=1h60m\n", "bad setting due=1h60m"),
    ("a 1 Due=1\n", "unknown setting Due=1"),
    ("a 1 due=1 due=2\n", "repeated setting due=2"),
])
def test_faulty_due(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: line 1: {fault}\n")
