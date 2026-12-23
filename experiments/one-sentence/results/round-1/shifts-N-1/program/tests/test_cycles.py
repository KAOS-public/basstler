import pytest

from cycles import find_cycle
from faults import Fault
from jobs import parse_jobs


@pytest.mark.parametrize(
    "text, cycle",
    [
        ("a 5 b\nb 5 c a\nc 5 a", "a b a"),
        ("a 1 a", "a a"),
        ("a 1 b\nb 1 a a\n", "a b a"),
        # The first job in a circle, not the first that waits for one.
        ("x 1 a\na 1 b\nb 1 a", "a b a"),
        # A job between two circles is in none.
        ("x 1 c\na 1 x b\nb 1 a\nc 1 c", "a b a"),
        # The first in the text, though another circle is found sooner.
        ("a 1 c\nb 1 b\nc 1 a", "a c a"),
        # The shortest, though a longer one goes further left.
        ("a 1 b d\nb 1 c\nc 1 a\nd 1 a", "a d a"),
        # Equally short: further left in the line, not earlier in the text.
        ("a 1 c b\nb 1 a\nc 1 a", "a c a"),
        # The first place where they differ decides.
        ("a 1 b c\nb 1 e d\nc 1 d\nd 1 a\ne 1 a", "a b e a"),
        # Names are printed as spelled on their own lines.
        ("Aa 1 BB\nbb 1 aA", "Aa bb Aa"),
        ("Build 1 build", "Build Build"),
        # A repeated dependency counts where it is written first, in any case.
        ("a 1 b c B\nb 1 A\nc 1 a", "a b a"),
        # A repeated dependency counts where it is written first.
        ("a 1 b c b\nb 1 a\nc 1 a", "a b a"),
    ],
)
def test_reports_the_circle(text, cycle):
    with pytest.raises(Fault) as caught:
        parse_jobs(text)
    assert str(caught.value) == f"cycle {cycle}"


def test_shared_dependencies_are_no_circle():
    assert find_cycle({"a": ("b", "c"), "b": ("d",), "c": ("d",), "d": ()}) is None


@pytest.mark.parametrize("closed", [False, True])
def test_long_chains_are_followed(closed):
    size = 20000
    graph = {str(i): (str(i + 1),) for i in range(size)}
    graph[str(size)] = ("0",) if closed else ()
    cycle = find_cycle(graph)
    assert (len(cycle) == size + 2) if closed else (cycle is None)
