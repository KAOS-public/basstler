import pytest
from test_faults import run

from faults import ArgumentFault
from options import Options, read_options


def printed(*lines):
    return 0, "".join(f"{line}\n" for line in lines).encode(), b""


EXAMPLE = b"build 30\nwire 50\npaint 20 build wire after=1h\n@pause 70 10\n"


def test_prints_all_lines():
    assert run(EXAMPLE, "why", "paint", "--workers", "2") == printed(
        "start 80",
        "build ends 30",
        "wire ends 50",
        "after 60",
        "ready 60",
        "delay 20",
    )


def test_delay_after_being_ready():
    text = b"a 10\nb 20 prio=9\nc 1 a\n"
    assert run(text, "why", "c") == printed(
        "start 30", "a ends 30", "ready 30", "delay 0"
    )
    text = b"a 10 prio=9\nb 20 prio=8\nc 1 a\n"
    assert run(text, "why", "c") == printed(
        "start 30", "a ends 10", "ready 10", "delay 20"
    )


def test_job_without_anything_to_wait_for():
    assert run(b"a 10 prio=9\nb 1\n", "why", "b") == printed(
        "start 10", "ready 0", "delay 10"
    )


def test_after_zero_is_shown():
    assert run(b"a 1 after=0\n", "why", "a") == printed(
        "start 0", "after 0", "ready 0", "delay 0"
    )


def test_dependencies_once_in_line_order_and_as_introduced():
    text = b"c 1 B a b A\nA 2\nb 3\n"
    assert run(text, "why", "C") == printed(
        "start 5", "b ends 3", "A ends 5", "ready 5", "delay 0"
    )


def test_workers_and_pauses_of_the_plan_count():
    text = b"a 10\nb 20\nc 15 a\n@pause 20 10\n"
    assert run(text, "why", "c", "--workers", "2") == printed(
        "start 30", "a ends 10", "ready 10", "delay 20"
    )
    text = b"@worker Ann\n@worker Bob\na 10\nb 5\n"
    assert run(text, "why", "b") == printed("start 0", "ready 0", "delay 0")


def test_clock_changes_points_but_not_the_delay():
    text = b"a 60 prio=9\nb 90 prio=8\nc 1 a after=30\n"
    assert run(text, "why", "--clock", "23:00", "c") == printed(
        "start 01:30+1",
        "a ends 00:00+1",
        "after 23:30",
        "ready 00:00+1",
        "delay 90",
    )


@pytest.mark.parametrize(
    "arguments",
    [
        ["paint", "--workers", "2"],
        ["--workers", "2", "paint"],
    ],
)
def test_name_stands_anywhere_among_the_options(arguments):
    assert read_options(arguments, True) == Options(workers=2, job="paint")


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "no job given"),
        (["--workers", "2"], "no job given"),
        (["--workers"], "missing value for --workers"),
        (["--clock", "x"], "bad value for --clock"),
        (["--other"], "unknown option --other"),
        (["a", "b"], "unexpected argument b"),
        (["a", "b", "--other"], "unexpected argument b"),
        (["--other", "a", "b"], "unknown option --other"),
    ],
)
def test_argument_faults(arguments, message):
    with pytest.raises(ArgumentFault) as caught:
        read_options(arguments, True)
    assert str(caught.value) == message


def test_missing_name_goes_before_text_faults():
    assert run(b"?\n", "why") == (2, b"", b"error: no job given\n")


@pytest.mark.parametrize("word", [b"Nope", b"", b"-x", b"\xff"])
def test_unknown_job(word):
    line = b"error: unknown job " + word + b"\n"
    assert run(b"a 1\n", "why", word) == (2, b"", line)


@pytest.mark.parametrize(
    "text, arguments, line",
    [
        (b"a\n", [], b"line 1: no length"),
        (b"a 1 a\n", [], b"cycle a a"),
        (b"a 1 needs=x\n", [], b"no worker can do a"),
        (b"@worker Ann\nb 1 on=Bo\n", ["--workers", "2"], b"unknown worker Bo"),
    ],
)
def test_text_faults_go_before_an_unknown_job(text, arguments, line):
    expected = (1, b"", b"error: " + line + b"\n")
    assert run(text, "why", "nope", *arguments) == expected
