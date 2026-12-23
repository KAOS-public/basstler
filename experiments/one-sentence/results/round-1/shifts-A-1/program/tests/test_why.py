import pytest

from test_plan import outcome

EXAMPLE = ("build 30\nwire 50\n"
           "paint 5 build wire after=60\n"
           "other 80 prio=9\n")


def test_example():
    expected = ("start 80\nbuild ends 30\nwire ends 50\n"
                "after 60\nready 60\ndelay 20\n")
    text = "@pause 60 20\nbuild 30\nwire 20 build\npaint 5 build wire after=60\n"
    assert outcome(text, "why", "paint") == (0, expected, "")


@pytest.mark.parametrize("text, name, expected", [
    ("a 5\n", "a", "start 0\nready 0\ndelay 0\n"),
    # A setting of 0 is still a setting.
    ("a 5 after=0\n", "a", "start 0\nafter 0\nready 0\ndelay 0\n"),
    # Waiting for the only worker is delay.
    ("a 5 prio=9\nb 1\n", "b", "start 5\nready 0\ndelay 5\n"),
    # Each dependency once, at its first place, spelled as on its own line.
    ("Ab 2\nc 3\nx 1 C ab c AB\n", "X",
     "start 5\nc ends 3\nAb ends 5\nready 5\ndelay 0\n"),
    # The latest line decides, here a dependency.
    ("a 9\nb 1 a after=4\n", "b", "start 9\na ends 9\nafter 4\nready 9\ndelay 0\n"),
])
def test_why(text, name, expected):
    assert outcome(text, "why", name) == (0, expected, "")


@pytest.mark.parametrize("arguments", [
    ["paint", "--clock", "23:00", "--workers", "3"],
    ["--clock", "23:00", "paint", "--workers", "3"],
    ["--clock", "23:00", "--workers", "3", "paint"],
])
def test_options_in_any_place(arguments):
    expected = ("start 00:00+1\nbuild ends 23:30\nwire ends 23:50\n"
                "after 00:00+1\nready 00:00+1\ndelay 0\n")
    assert outcome(EXAMPLE, "why", *arguments) == (0, expected, "")


def test_named_workers_and_delay_in_minutes():
    text = "@worker ann\na 90 prio=9\nb 1\n"
    expected = "start 01:30\nready 00:00\ndelay 90\n"
    assert outcome(text, "why", "b", "--clock", "00:00") == (0, expected, "")


@pytest.mark.parametrize("arguments, fault", [
    ([], "no job given"),
    (["--workers", "2"], "no job given"),
    (["--workers"], "missing value for --workers"),
    (["--clock", "a"], "bad value for --clock"),
    (["--bad"], "unknown option --bad"),
    (["--workers", "1", "--workers", "1"], "repeated option --workers"),
    (["a", "b"], "unexpected argument b"),
    (["a", "a"], "unexpected argument a"),
    (["a", "b", "--bad"], "unexpected argument b"),
])
def test_argument_faults(arguments, fault):
    # They are reported before the faults of the text.
    assert outcome("x\n", "why", *arguments) == (2, "", f"error: {fault}\n")


@pytest.mark.parametrize("name", ["b", "B!", "", "-a"])
def test_unknown_job(name):
    fault = f"error: unknown job {name}\n"
    assert outcome("a 1\n", "why", name) == (2, "", fault)


@pytest.mark.parametrize("text, arguments, fault", [
    ("a\n", [], "line 1: no length"),
    ("a 1 a\n", [], "cycle a a"),
    ("a 1 needs=x\n", [], "no worker can do a"),
    ("@worker ann\n@worker bob\na 1 on=bob\n", ["--workers", "1"],
     "unknown worker bob"),
])
def test_text_faults_go_before_unknown_job(text, arguments, fault):
    assert outcome(text, "why", "nothing", *arguments) == (1, "", f"error: {fault}\n")


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
def test_other_commands_take_no_job(command):
    expected = (2, "", "error: unexpected argument a\n")
    assert outcome("a 1\n", command, "a") == expected
