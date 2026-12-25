import pytest
from running import assert_fault, assert_output, assert_plan, run


def test_example():
    assert_plan("sweep 10\nbuild 30 prio=8\n",
                "0 30 build", "30 40 sweep")


def test_a_job_without_priority_has_5():
    assert_plan("a 1 prio=4\nb 1\nc 1 prio=5\nd 1 prio=6\n",
                "0 1 d", "1 2 b", "2 3 c", "3 4 a")


def test_lowest_and_highest_priority():
    assert_plan("a 1 prio=0\nb 1 prio=9\n", "0 1 b", "1 2 a")


def test_priority_does_not_let_a_job_start_before_its_needs():
    assert_plan("a 1 b prio=9\nc 1\nb 1 prio=1\n",
                "0 1 c", "1 2 b", "2 3 a")


def test_freed_job_of_higher_priority_goes_before_waiting_ones():
    assert_plan("a 1 prio=7\nb 1\nc 1 a prio=8\n",
                "0 1 a", "1 2 c", "2 3 b")


def test_highest_priority_gets_the_lowest_worker():
    assert_output(run("a 2\nb 1 prio=9\n", "plan", "--workers", "2"),
                  "0 1 b 1", "0 2 a 2")


@pytest.mark.parametrize("words", [
    "prio=9 a c", "a prio=9 c", "a c prio=9",
])
def test_setting_before_between_or_after_needs(words):
    assert_plan(f"a 1\nb 1 {words}\nc 1\nd 1 prio=8\n",
                "0 1 d", "1 2 a", "2 3 c", "3 4 b")


def test_setting_before_a_comment():
    assert_plan("a 1\nb 1 prio=6#prio=x\n", "0 1 b", "1 2 a")


@pytest.mark.parametrize("word, fault", [
    ("size=1", "unknown setting"),
    ("Prio=1", "unknown setting"),
    ("PRIO=1", "unknown setting"),
    ("=1", "unknown setting"),
    ("=", "unknown setting"),
    ("a=prio=1", "unknown setting"),
    ("prio=", "bad setting"),
    ("prio=10", "bad setting"),
    ("prio=05", "bad setting"),
    ("prio=-1", "bad setting"),
    ("prio=+1", "bad setting"),
    ("prio=x", "bad setting"),
    ("prio==1", "bad setting"),
    ("prio=1=2", "bad setting"),
    ("prio=٣", "bad setting"),
])
def test_faulty_setting(word, fault):
    assert_fault(run(f"a 1 {word}\n", "plan"), 1, f"line 1: {fault} {word}")


@pytest.mark.parametrize("second", ["prio=1", "prio=2", "prio=x", "prio="])
def test_repeated_setting_quotes_the_second_word(second):
    assert_fault(run(f"a 1 prio=1 {second}\n", "plan"), 1,
                 f"line 1: repeated setting {second}")


def test_setting_may_stand_once_on_each_line():
    assert_plan("a 1 prio=1\nb 1 prio=1\n", "0 1 a", "1 2 b")


@pytest.mark.parametrize("words, fault", [
    ("x prio=a", "unknown job x"),
    ("prio=a x", "bad setting prio=a"),
    ("b! k=1", "bad name b!"),
    ("k=1 b!", "unknown setting k=1"),
    ("prio=1 prio=2 x", "repeated setting prio=2"),
])
def test_leftmost_fault_of_the_line(words, fault):
    assert_fault(run(f"a 1 {words}\n", "plan"), 1, f"line 1: {fault}")


@pytest.mark.parametrize("line, fault", [
    ("a=1 1", "bad name a=1"),
    ("a prio=1", "bad length prio=1"),
    ("a prio=1 1", "bad length prio=1"),
])
def test_no_settings_up_to_the_length(line, fault):
    assert_fault(run(f"{line}\n", "plan"), 1, f"line 1: {fault}")


def test_setting_fault_goes_before_a_cycle():
    assert_fault(run("a 1 a\nb 1 k=v\n", "plan"), 1,
                 "line 2: unknown setting k=v")


def test_setting_that_is_not_utf8_is_quoted_as_written():
    result = run(b"a 1 k\xff=1\n", "plan")
    assert result.returncode == 1
    assert result.stderr == b"error: line 1: unknown setting k\xff=1\n"
