import pytest

from running import assert_fault, assert_output, run_command


def assert_plan(text, *lines, arguments=()):
    assert_output(run_command(text, ["plan", *arguments]), lines)


def test_higher_priority_goes_first():
    assert_plan("sweep 10\nbuild 30 prio=8", "0 30 build", "30 40 sweep")


def test_priority_is_5_without_the_setting():
    assert_plan(
        "low 1 prio=4\nplain 1\nsame 1 prio=5\nhigh 1 prio=6",
        "0 1 high", "1 2 plain", "2 3 same", "3 4 low",
    )


def test_limits_of_priority():
    assert_plan("a 1 prio=0\nb 1 prio=9", "0 1 b", "1 2 a")


def test_priority_does_not_let_a_job_start_before_its_dependencies():
    assert_plan("a 1 prio=9 b\nb 1 prio=0\nc 1", "0 1 c", "1 2 b", "2 3 a")


def test_job_becoming_ready_goes_before_lower_ones_waiting():
    assert_plan("a 1 prio=9\nb 1\nc 1 a prio=7", "0 1 a", "1 2 c", "2 3 b")


def test_priority_decides_which_jobs_get_the_workers():
    assert_plan(
        "a 2\nb 2 prio=7\nc 2 prio=8",
        "0 2 c 1", "0 2 b 2", "2 4 a 1",
        arguments=["--workers", "2"],
    )


def test_settings_stand_anywhere_among_the_dependencies():
    assert_plan("c 1 a prio=9 b\na 1\nb 1\nd 1", "0 1 a", "1 2 b",
                "2 3 c", "3 4 d")


def test_comment_ends_the_settings():
    assert_plan("a 1 prio=1#prio=2\nb 1 # prio=x", "0 1 b", "1 2 a")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("a 1 size=2", "line 1: unknown setting size=2"),
        ("a 1 PRIO=2", "line 1: unknown setting PRIO=2"),
        ("a 1 Prio=x", "line 1: unknown setting Prio=x"),
        ("a 1 =", "line 1: unknown setting ="),
        ("a 1 =prio", "line 1: unknown setting =prio"),
        ("a 1 b!=1", "line 1: unknown setting b!=1"),
        ("a 1 prio=", "line 1: bad setting prio="),
        ("a 1 prio=10", "line 1: bad setting prio=10"),
        ("a 1 prio=05", "line 1: bad setting prio=05"),
        ("a 1 prio=-1", "line 1: bad setting prio=-1"),
        ("a 1 prio=\u0661", "line 1: bad setting prio=\u0661"),
        ("a 1 prio==1", "line 1: bad setting prio==1"),
        ("a 1 prio=1=2", "line 1: bad setting prio=1=2"),
        ("a 1 prio=1\t", "line 1: bad setting prio=1\t"),
        ("a 1 prio=1 prio=1", "line 1: repeated setting prio=1"),
        ("a 1 prio=1 a prio=2", "line 1: repeated setting prio=2"),
        ("a 1 prio=1 prio=x", "line 1: bad setting prio=x"),
        ("a 1 x prio=x", "line 1: unknown job x"),
        ("a 1 prio=x x", "line 1: bad setting prio=x"),
        ("a 0 prio=x", "line 1: bad length 0"),
        ("a prio=1", "line 1: bad length prio=1"),
        ("a=1 1", "line 1: bad name a=1"),
        ("a 1\nb 1 size=1\nc", "line 2: unknown setting size=1"),
        ("a 1 a\nb 1 prio=x", "line 2: bad setting prio=x"),
    ],
)
def test_setting_faults(text, fault):
    assert_fault(run_command(text, ["plan"]), 1, fault.encode())
