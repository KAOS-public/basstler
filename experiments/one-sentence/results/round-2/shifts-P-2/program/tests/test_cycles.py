import pytest
from running import assert_fault, run


def assert_cycle(text, cycle):
    assert_fault(run(text, "plan"), 1, f"cycle {cycle}")


@pytest.mark.parametrize("text, cycle", [
    ("a 5 b\nb 5 c a\nc 5 a\n", "a b a"),
    ("a 1 a\n", "a a"),
    ("a 1 b a\nb 1 a\n", "a a"),
    ("a 1 b\nb 1 c\nc 1 a\n", "a b c a"),
])
def test_cycle(text, cycle):
    assert_cycle(text, cycle)


def test_first_job_is_on_the_cycle_not_merely_waiting_for_it():
    assert_cycle("x 1 b\nfree 1\nc 1 b\nb 1 c\n", "c b c")


def test_job_between_two_cycles_is_on_neither():
    assert_cycle("m 1 c\na 1 m b\nb 1 a\nc 1 d\nd 1 c\n", "a b a")
    assert_cycle("m 1 c\nc 1 d\nd 1 c\na 1 m b\nb 1 a\n", "c d c")


def test_first_job_in_the_text_decides_between_separate_cycles():
    assert_cycle("a 1 b\nc 1 c\nb 1 a\n", "a b a")


def test_shortest_goes_before_leftmost():
    assert_cycle("a 1 b d\nb 1 c\nc 1 a\nd 1 a\n", "a d a")


@pytest.mark.parametrize("needs, cycle", [("b c", "a b a"), ("c b", "a c a")])
def test_leftmost_of_equally_short_cycles(needs, cycle):
    assert_cycle(f"a 1 {needs}\nb 1 a\nc 1 a\n", cycle)


def test_first_difference_decides_between_equally_short_cycles():
    text = "a 1 b c\nc 1 d\nb 1 e d\nd 1 a\ne 1 a\n"
    assert_cycle(text, "a b e a")


def test_repeated_dependency_counts_where_it_is_first_written():
    assert_cycle("a 1 c b c\nb 1 a\nc 1 a\n", "a c a")


def test_line_fault_goes_before_a_cycle():
    assert_fault(run("a 1 a\nb\n", "plan"), 1, "line 2: no length")


@pytest.mark.parametrize("last_need", ["j0", "j19999"])
def test_long_cycle_and_long_way_into_a_cycle(last_need):
    count = 20000
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(count - 1))
    text += f"j{count - 1} 1 {last_need}\n"
    first = 0 if last_need == "j0" else count - 1
    names = [f"j{i}" for i in range(first, count)] + [last_need]
    assert_cycle(text, " ".join(names))
