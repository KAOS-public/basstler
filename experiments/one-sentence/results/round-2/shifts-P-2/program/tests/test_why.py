import pytest
from running import assert_fault, assert_output, run


def assert_why(text, arguments, *lines):
    assert_output(run(text, "why", *arguments), *lines)


def test_all_lines():
    text = "build 30\nwire 50\npaint 10 wire build after=60\n@pause 60 20\n"
    assert_why(text, ("paint", "--workers", "2"), "start 80", "wire ends 50",
               "build ends 30", "after 60", "ready 60", "delay 20")


def test_job_that_waits_for_nothing():
    assert_why("a 5\n", ("a",), "start 0", "ready 0", "delay 0")


def test_delay_for_a_worker():
    assert_why("a 5\nb 1\n", ("b",), "start 5", "ready 0", "delay 5")


def test_after_of_0_is_shown():
    assert_why("a 5 after=0\n", ("a",),
               "start 0", "after 0", "ready 0", "delay 0")


def test_dependency_may_be_the_latest():
    assert_why("a 9\nb 1 after=3 a\n", ("b",),
               "start 9", "a ends 9", "after 3", "ready 9", "delay 0")


def test_each_dependency_once_as_its_own_line_spells_it():
    text = "Aa 2\nb 3\nc 1 B aa b AA\n"
    assert_why(text, ("C",), "start 5", "b ends 3", "Aa ends 5",
               "ready 5", "delay 0")


def test_only_direct_dependencies():
    assert_why("a 1\nb 1 a\nc 1 b\n", ("c",),
               "start 2", "b ends 2", "ready 2", "delay 0")


def test_clock_writes_points_but_not_the_delay():
    text = "a 30\nb 1 a after=60\n@pause 60 20\n"
    assert_why(text, ("--clock", "23:00", "b"), "start 00:20+1",
               "a ends 23:30", "after 00:00+1", "ready 00:00+1", "delay 20")


def test_clock_writes_ready_without_waiting():
    assert_why("a 1\n", ("a", "--clock", "08:00"),
               "start 08:00", "ready 08:00", "delay 0")


def test_named_workers():
    text = "@worker x\n@worker y paint\na 5\nb 5 needs=paint\nc 1 needs=paint\n"
    assert_why(text, ("c",), "start 5", "ready 0", "delay 5")


@pytest.mark.parametrize("name", ["-a", "plan", "why", "2"])
def test_unusual_names(name):
    assert_why(f"{name} 1\n", (name,), "start 0", "ready 0", "delay 0")


@pytest.mark.parametrize("arguments, message", [
    ((), "no job given"),
    (("--workers", "2"), "no job given"),
    (("--workers",), "missing value for --workers"),
    (("--clock", "x"), "bad value for --clock"),
    (("--other",), "unknown option --other"),
    (("--workers", "1", "--workers"), "repeated option --workers"),
    (("a", "b"), "unexpected argument b"),
    (("a", "a"), "unexpected argument a"),
    (("a", "--workers", "1", "b", "--other"), "unexpected argument b"),
    (("a", "--other", "b"), "unknown option --other"),
    (("a", "--workers"), "missing value for --workers"),
    # An option's value is not the name.
    (("--workers", "a"), "bad value for --workers"),
])
def test_faulty_arguments(arguments, message):
    assert_fault(run("?\n", "why", *arguments), 2, message)


@pytest.mark.parametrize("word", ["b", "", "a!", "-x", "\u212a"])
def test_unknown_job(word):
    assert_fault(run("a 1\nk 1\n", "why", word), 2, f"unknown job {word}")


def test_unknown_job_in_a_text_without_jobs():
    assert_fault(run("", "why", "a"), 2, "unknown job a")


def test_unknown_job_that_is_not_utf8_is_quoted_as_written():
    result = run(b"", "why", b"a\xff")
    assert result.returncode == 2
    assert result.stderr == b"error: unknown job a\xff\n"


@pytest.mark.parametrize("text, arguments, message", [
    ("a\n", (), "line 1: no length"),
    ("a 1 a\n", (), "cycle a a"),
    ("a 1 needs=x\n", (), "no worker can do a"),
    ("@worker x\n@worker y\na 1 on=y\n", ("--workers", "1"),
     "unknown worker y"),
])
def test_text_faults_go_before_unknown_job(text, arguments, message):
    assert_fault(run(text, "why", "nowhere", *arguments), 1, message)
