import pytest

from test_faults import assert_argument_fault, assert_fault
from test_plan import assert_output


def test_every_line():
    assert_output(
        "build 30\nwire 50\n@pause 60 20\npaint 5 build wire after=60\n",
        "start 80\nbuild ends 30\nwire ends 50\nafter 60\nready 60\n"
        "delay 20\n",
        "why", "paint", "--workers", "2")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("a 5\n", "start 0\nready 0\ndelay 0\n"),
        ("a 5 after=0\n", "start 0\nafter 0\nready 0\ndelay 0\n"),
        ("a 5 after=1h\n", "start 60\nafter 60\nready 60\ndelay 0\n"),
        # A busy worker delays.
        ("b 7 prio=9\na 5\n", "start 7\nready 0\ndelay 7\n"),
        # So does a pause.
        ("a 5\n@pause 2 8\n", "start 10\nready 0\ndelay 10\n"),
        # Dependencies in the order of the line, once, spelled as their own.
        ("B 2\nC 3\na 1 c b C\n",
         "start 5\nC ends 3\nB ends 5\nready 5\ndelay 0\n"),
    ],
)
def test_why(text, expected):
    assert_output(text, expected, "why", "a")


def test_name_in_other_case():
    assert_output("Paint 1\n", "start 0\nready 0\ndelay 0\n", "why", "pAINT")


def test_name_with_leading_hyphen():
    assert_output("-a 1\n", "start 0\nready 0\ndelay 0\n", "why", "-a")


def test_named_workers_and_skills():
    assert_output(
        "a 5\nb 5 needs=x\n@worker bob\n@worker ann x\n",
        "start 0\nready 0\ndelay 0\n",
        "why", "b")


@pytest.mark.parametrize(
    "arguments",
    [("why", "--clock", "23:00", "b"), ("why", "b", "--clock", "23:00")])
def test_clock(arguments):
    assert_output(
        "a 90\nb 1 a after=10\n",
        "start 00:30+1\na ends 00:30+1\nafter 23:10\nready 00:30+1\n"
        "delay 0\n",
        *arguments)


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (("why",), "no job given"),
        (("why", "--workers", "2"), "no job given"),
        (("why", "--workers"), "missing value for --workers"),
        (("why", "--workers", "a"), "bad value for --workers"),
        (("why", "--other"), "unknown option --other"),
        (("why", "a", "b"), "unexpected argument b"),
        (("why", "a", "--workers", "2", "a"), "unexpected argument a"),
    ],
)
@pytest.mark.parametrize("text", ["a 1\n", "a\n"])
def test_why_argument_fault(text, arguments, fault):
    assert_argument_fault(text, arguments, fault)


@pytest.mark.parametrize("word", ["b", "B!", "", "é"])
def test_unknown_job(word):
    assert_argument_fault("a 1\n", ("why", word), f"unknown job {word}")


@pytest.mark.parametrize(
    "text, options, fault",
    [
        ("a\n", (), "line 1: no length"),
        ("a 1 a\n", (), "cycle a a"),
        ("a 1 needs=x\n", (), "no worker can do a"),
        ("@worker ann\n@worker bob\na 1 on=bob\n", ("--workers", "1"), "unknown worker bob"),
    ],
)
def test_text_fault_comes_before_unknown_job(text, options, fault):
    assert_fault(text, fault, "why", "nothing", *options)
