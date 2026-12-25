import random
from itertools import permutations

import pytest

from test_faults import assert_fault
from test_plan import run
from cycles import find_cycle


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        ("a 1 b", "line 1: unknown job b"),
        ("\na 1\n\nb 1 a x y", "line 4: unknown job x"),
        ("a 1 x b!", "line 1: unknown job x"),
        ("a 1 b! x", "line 1: bad name b!"),
        ("a x y", "line 1: bad length x"),
        ("a 1\na 1 y", "line 2: duplicate job a"),
        ("a 1 x\nb", "line 1: unknown job x"),
        ("a 1 a\nb 1 x", "line 2: unknown job x"),
    ],
)
def test_unknown_job(text, fault):
    assert_fault(text, fault)


@pytest.mark.parametrize("faulty_line", ["b", "b x", "b 1 c!"])
def test_job_with_a_faulty_line_still_counts(faulty_line):
    result = run(f"a 1 b\n{faulty_line}", "plan")

    assert result.stderr.startswith("error: line 2: ")


@pytest.mark.parametrize(
    "text, cycle",
    [
        ("a 5 b\nb 5 c a\nc 5 a", "a b a"),
        ("a 1 a", "a a"),
        # The first job in the text that is on a circle, not one waiting for it.
        ("x 1 b\nb 1 c\nc 1 b", "b c b"),
        # The first in the text, even if a later circle is shorter.
        ("a 1 b\nb 1 c\nc 1 a\nd 1 d", "a b c a"),
        # The shortest, even if a longer one starts further left.
        ("a 1 b d\nb 1 c\nc 1 a\nd 1 a", "a d a"),
        # Equally short: further left in the line, not earlier in the text.
        ("a 1 c b\nb 1 a\nc 1 a", "a c a"),
        ("a 1 b c\nb 1 e d\nc 1 d\nd 1 a\ne 1 a", "a b e a"),
        ("a 1 b c b\nb 1 a\nc 1 a", "a b a"),
    ],
)
def test_cycle(text, cycle):
    assert_fault(text, f"cycle {cycle}")


def test_very_long_cycle():
    names = [f"j{i}" for i in range(20000)]
    lines = [f"{name} 1 {after}"
             for name, after in zip(names, names[1:] + names[:1])]

    assert_fault("\n".join(lines), f"cycle {' '.join(names)} j0")


def steps(circle):
    return zip(circle, circle[1:])


def circles_through(graph, start, length):
    """Return the circles through start with length other jobs."""
    others = [name for name in graph if name != start]
    candidates = ([start, *middle, start]
                  for middle in permutations(others, length))
    return [circle for circle in candidates
            if all(after in graph[name] for name, after in steps(circle))]


def cycle_by_trying_all(graph):
    """Try every circle: by first job, then length, then places in lines."""
    def places(circle):
        return [graph[name].index(after) for name, after in steps(circle)]

    for start in graph:
        for length in range(len(graph)):
            circles = circles_through(graph, start, length)
            if circles:
                return min(circles, key=places)
    return None


def test_cycle_agrees_with_trying_all():
    chance = random.Random(3)
    for _ in range(3000):
        names = "abcdef"[:chance.randint(1, 6)]
        graph = {
            name: chance.sample(
                names, min(len(names), chance.choice([0, 0, 1, 1, 2, 3])))
            for name in names
        }

        assert find_cycle(graph) == cycle_by_trying_all(graph), graph
