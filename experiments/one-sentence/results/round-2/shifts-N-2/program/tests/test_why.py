import pytest

from running import assert_fault, assert_output, run_command

EXAMPLE = (
    "build 30\nwire 20 after=30 prio=6\n"
    "sweep 30\npaint 5 build wire after=1h"
)


def assert_why(text, arguments, *lines):
    assert_output(run_command(text, ["why", *arguments]), lines)


def test_example_of_the_readme():
    assert_why(
        EXAMPLE, ["paint"],
        "start 80", "build ends 30", "wire ends 50", "after 60", "ready 60",
        "delay 20",
    )


def test_job_without_dependencies_and_after():
    assert_why("a 5", ["a"], "start 0", "ready 0", "delay 0")


def test_after_of_zero_is_shown():
    assert_why(
        "a 5 after=0", ["a"],
        "start 0", "after 0", "ready 0", "delay 0",
    )


def test_dependencies_once_in_the_order_of_the_line():
    assert_why(
        "c 1 B a b\nA 3\nb 2", ["C"],
        "start 5", "b ends 5", "A ends 3", "ready 5", "delay 0",
    )


def test_clock_changes_points_but_not_the_delay():
    assert_why(
        EXAMPLE, ["--clock", "23:00", "paint"],
        "start 00:20+1", "build ends 23:30", "wire ends 23:50",
        "after 00:00+1", "ready 00:00+1", "delay 20",
    )


def test_minute_zero_is_shown_by_the_clock():
    assert_why(
        "a 5", ["a", "--clock", "08:00"],
        "start 08:00", "ready 08:00", "delay 0",
    )


def test_workers_and_pauses_shape_the_plan():
    assert_why(
        "a 10\nb 10", ["b", "--workers", "2"],
        "start 0", "ready 0", "delay 0",
    )
    assert_why("a 10\n@pause 5 10", ["a"], "start 15", "ready 0", "delay 15")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        ([], b"no job given"),
        (["--clock", "00:00"], b"no job given"),
        (["--workers"], b"missing value for --workers"),
        (["--workers", "x"], b"bad value for --workers"),
        (["--workers", "a"], b"bad value for --workers"),
        (["--other"], b"unknown option --other"),
        (["a", "b"], b"unexpected argument b"),
        (["a", "a"], b"unexpected argument a"),
        (["a", "b", "--other"], b"unexpected argument b"),
    ],
)
def test_argument_faults(arguments, fault):
    assert_fault(run_command("!", ["why", *arguments]), 2, fault)


@pytest.mark.parametrize(
    "word, quoted",
    [
        ("Nope", b"Nope"), ("", b""), ("-a", b"-a"), (b"\xff", b"\xff"),
        ("a\nb", b"a\\nb"), ("\u212a", "\u212a".encode()),
    ],
)
def test_unknown_job(word, quoted):
    result = run_command("a 1\nk 1", ["why", word])
    assert_fault(result, 2, b"unknown job " + quoted)


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a", b"line 1: no length"),
        ("a 1 a", b"cycle a a"),
        ("a 1 needs=x", b"no worker can do a"),
    ],
)
def test_faults_of_the_text_go_before_an_unknown_job(text, fault):
    assert_fault(run_command(text, ["why", "nope"]), 1, fault)


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
def test_other_commands_take_no_job(command):
    result = run_command("a 1", [command, "a"])
    assert_fault(result, 2, b"unexpected argument a")
