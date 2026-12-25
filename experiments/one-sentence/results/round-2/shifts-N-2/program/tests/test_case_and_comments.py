import pytest

from running import assert_fault, assert_output, run_command


def assert_plan(text, *lines):
    assert_output(run_command(text, ["plan"]), lines)


def test_names_are_printed_as_introduced():
    assert_plan(
        "Build 30   # the shell\npaint 20 BUILD#walls\n",
        "0 30 Build", "30 50 paint",
    )


def test_dependency_may_differ_in_case_from_a_later_job():
    assert_plan("a 1 B\nb 1", "0 1 b", "1 2 a")


def test_dependency_before_its_job_takes_the_spelling_of_the_job():
    assert_plan("b 1 A a\nA 2", "0 2 A", "2 3 b")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("Build 1\nbuild 2", "line 2: duplicate job build"),
        ("build 1\nBUILD", "line 2: duplicate job BUILD"),
        ("a 1 MisSing", "line 1: unknown job MisSing"),
        ("A x", "line 1: bad length x"),
        # The Kelvin sign is no name and so is not the job k.
        ("a 1 k\n\u212a 1", "line 1: unknown job k"),
        # Cycles show each job as its own line spells it.
        ("Aa 1 BB\nbB 1 aA", "cycle Aa bB Aa"),
        ("Self 1 SELF", "cycle Self Self"),
        ("# one\n\n  # two\na # no length here", "line 4: no length"),
        ("a 1\t# tab", "line 1: bad length 1\t"),
        ("a 1 b # c\n# b 1", "line 1: unknown job b"),
    ],
)
def test_faults(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault.encode())


@pytest.mark.parametrize(
    "text",
    ["a 1#", "a 1 # b x ! # more", "#\na 1\r\n#"],
)
def test_comments_are_ignored(text):
    assert_plan(text, "0 1 a")


def test_comment_may_hold_bytes_that_are_not_utf_8():
    assert_plan(b"a 1 #\xff", "0 1 a")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["PLAN"], b"unknown command PLAN"),
        (["plan", "--WORKERS", "1"], b"unknown option --WORKERS"),
    ],
)
def test_commands_and_options_keep_their_case(arguments, fault):
    assert_fault(run_command("", arguments), 2, fault)
