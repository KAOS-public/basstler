import pytest

from test_plan import outcome

EXAMPLE = "build 30\nsweep 15\n@pause 30 5\npaint 20 build\n"


def test_example():
    expected = "from 0 to 55 step 10\n1 ######\n2 ##.=..\n"
    assert outcome(EXAMPLE, "chart", "--step", "10", "--workers", "2") == (
        0, expected, "")


@pytest.mark.parametrize("text, arguments, expected", [
    # The step is 15 by default.
    ("a 31\n", [], "from 0 to 31 step 15\n1 ###\n"),
    # A job that ends as a step ends has no part in the next one.
    ("a 10\nb 10\n", ["--step", "10"], "from 0 to 20 step 10\n1 ##\n"),
    # A pause that starts as a step ends, or ends as it starts, is not in it.
    ("a 1\nb 1 after=30\n@pause 10 10\n", ["--step", "10"],
     "from 0 to 31 step 10\n1 #=.#\n"),
    # One minute of pause marks the step.
    ("a 1\nb 1 after=30\n@pause 19 2\n", ["--step", "10"],
     "from 0 to 31 step 10\n1 #==#\n"),
    # The last step is cut off, so a pause from the end on does not count.
    ("a 1\n@pause 1 5\n@pause 8 5\n", ["--step", "10"],
     "from 0 to 1 step 10\n1 #\n"),
    ("a 5 after=10\n@pause 0 10\n@pause 15 5\n", ["--step", "5"],
     "from 0 to 15 step 5\n1 ==#\n"),
    # Overlapping pauses.
    ("a 1 after=5\n@pause 1 3\n@pause 2 1\n@pause 3 2\n", ["--step", "1"],
     "from 0 to 6 step 1\n1 .====#\n"),
    # Names are filled up, workers stand in their order, idle ones too.
    ("@worker Christine\n@worker bo\na 1\n", [],
     "from 0 to 1 step 15\nChristine #\nbo        .\n"),
    ("@worker ann\n@worker christine\na 1\n", ["--workers", "1"],
     "from 0 to 1 step 15\nann #\n"),
    ("a 2h\n", ["--step", "1h"], "from 0 to 120 step 60\n1 ##\n"),
    ("a 2\n", ["--step", "99999"], "from 0 to 2 step 99999\n1 #\n"),
    ("a 90\n", ["--clock", "23:00", "--step", "30m"],
     "from 23:00 to 00:30+1 step 30\n1 ###\n"),
])
def test_chart(text, arguments, expected):
    assert outcome(text, "chart", *arguments) == (0, expected, "")


@pytest.mark.parametrize("text", ["", "@worker ann\n@pause 0 5\n"])
def test_no_jobs(text):
    assert outcome(text, "chart") == (0, "from 0 to 0 step 15\n", "")


@pytest.mark.parametrize("arguments, fault", [
    (["--step"], "missing value for --step"),
    (["--step", "0"], "bad value for --step"),
    (["--step", "100000"], "bad value for --step"),
    (["--step", "x"], "bad value for --step"),
    (["--step", "1", "--step", "1"], "repeated option --step"),
    (["a"], "unexpected argument a"),
])
def test_argument_faults(arguments, fault):
    assert outcome("", "chart", *arguments) == (2, "", f"error: {fault}\n")


@pytest.mark.parametrize("command", ["plan", "summary", "critical", "why"])
def test_only_chart_takes_a_step(command):
    assert outcome("a 1\n", command, "--step", "5") == (
        2, "", "error: unknown option --step\n")


def test_faulty_text():
    assert outcome("a\n", "chart") == (1, "", "error: line 1: no length\n")
