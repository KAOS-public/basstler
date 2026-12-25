import pytest

from running import run_command


def assert_cycle(text, names):
    result = run_command(text, ["plan"])
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == f"error: cycle {names}\n".encode()


@pytest.mark.parametrize(
    "text, names",
    [
        ("a 5 b\nb 5 c a\nc 5 a", "a b a"),
        ("a 1 a", "a a"),
        ("ok 1\na 1 b\nb 1 a", "a b a"),
        # The first job in a circle, not the first that waits for one.
        ("x 1 b\nb 1 c\nc 1 b", "b c b"),
        # A job between two circles is in none.
        ("x 1 y\nm 1 x n\nn 1 m\ny 1 y", "m n m"),
        ("m 1 n\nx 1 y\nn 1 m x\ny 1 x", "m n m"),
        # The first in the text, not the shortest circle.
        ("a 1 b\nb 1 c\nc 1 a\nd 1 d", "a b c a"),
        # The shortest circle goes before the leftmost dependency.
        ("a 1 b d\nb 1 c\nc 1 a\nd 1 a", "a d a"),
        ("a 1 b a\nb 1 a", "a a"),
        # Equally short: the leftmost dependency, not the earliest line.
        ("a 1 c b\nb 1 a\nc 1 a", "a c a"),
        ("a 1 b c b\nb 1 a\nc 1 a", "a b a"),
        # The first difference decides, not a later one.
        ("a 1 b c\nb 1 e d\nc 1 d\nd 1 a\ne 1 a", "a b e a"),
    ],
)
def test_circle(text, names):
    assert_cycle(text, names)


def test_long_circle():
    size = 20000
    text = "".join(f"j{i} 1 j{(i + 1) % size}\n" for i in range(size))
    names = " ".join(f"j{i}" for i in range(size))
    assert_cycle(text, f"{names} j0")


def test_circle_at_the_end_of_a_long_chain():
    size = 20000
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(size))
    assert_cycle(text + f"j{size} 1 j{size}", f"j{size} j{size}")
