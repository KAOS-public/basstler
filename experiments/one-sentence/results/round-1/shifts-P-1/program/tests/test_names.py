"""Upper and lower case in names, and comments."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run


def test_the_example_of_the_requirement():
    assert_plan(
        "Build 30   # the shell\npaint 20 BUILD#walls\n",
        "0 30 Build",
        "30 50 paint",
    )


def test_names_are_printed_as_on_their_own_line():
    assert_plan(
        "PAINT 2 build\nBuIlD 3\ndry 1 paint Paint\n",
        "0 3 BuIlD",
        "3 5 PAINT",
        "5 6 dry",
    )


def test_spellings_of_one_dependency_count_once():
    assert_plan("b 1 A a\na 2\n", "0 2 a", "2 3 b")


def test_names_as_printed_with_workers():
    assert_plan("b 1 A\nA 2\n", "0 2 A 1", "2 3 b 1", options=("--workers", "2"))


@pytest.mark.parametrize(
    "text, fault",
    [
        ("Build 1\nbuild 1", "line 2: duplicate job build"),
        ("build 1\nBUILD", "line 2: duplicate job BUILD"),
        ("a 1 Nope\nb 1", "line 1: unknown job Nope"),
        ("a 1 B!\nb 1", "line 1: bad name B!"),
        ("A 1 b\nB 1 a", "cycle A B A"),
        ("Ab 1 aB", "cycle Ab Ab"),
        ("a 1 A", "cycle a a"),
        # Equally short: the one written further left, however it is spelled.
        ("a 1 C b\nB 1 A\nc 1 a", "cycle a c a"),
        # A later line with a fault still names its job.
        ("a 1 B\nb", "line 2: no length"),
        # The Kelvin sign is no k, though its lower case is one.
        ("a 1 k\n\u212a 1", "line 1: unknown job k"),
    ],
)
def test_faults_with_names(text, fault):
    assert_fault(run(text, "plan"), 1, fault)


@pytest.mark.parametrize(
    "text",
    ["#", "# a 1", "   # x\n#y 2 z\n", "## a # b\r\n"],
)
def test_lines_with_only_a_comment_are_blank(text):
    assert_plan(text)


@pytest.mark.parametrize(
    "line",
    ["a 1#", "a 1# b!", "a 1 #nope", "a 1 # x # y", "a 1\t#\f\u2028 z"],
)
def test_a_comment_and_the_rest_of_its_line_are_ignored(line):
    assert_plan(line + "\nb 1\n", "0 1 a", "1 2 b")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("# one\n\n# three\na", "line 4: no length"),
        ("a #5", "line 1: no length"),
        ("a 1#0 b\nb x#", "line 2: bad length x"),
        ("a! # b", "line 1: bad name a!"),
        # A job that is only in a comment does not exist.
        ("a 1 b\n# b 1", "line 1: unknown job b"),
    ],
)
def test_faults_around_comments(text, fault):
    assert_fault(run(text, "plan"), 1, fault)


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["PLAN"], "unknown command PLAN"),
        (["plan", "--WORKERS", "2"], "unknown option --WORKERS"),
        (["plan#"], "unknown command plan#"),
        (["plan", "--workers", "2#"], "bad value for --workers"),
    ],
)
def test_arguments_that_are_not_names_stay_exact(arguments, fault):
    assert_fault(run("a 1\n", *arguments), 2, fault)
