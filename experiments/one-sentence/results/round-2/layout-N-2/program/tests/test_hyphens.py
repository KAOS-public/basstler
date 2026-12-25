import pytest

from test_render import run


def narrow(text):
    result = run(text, "render", "--width", "20")
    assert result.returncode == 0
    return result.stdout


def test_example():
    assert narrow("see abcdefghijklmnopqrstuvwxyz now") == (
        "see\nabcdefghijklmnopqrs-\ntuvwxyz now\n"
    )


@pytest.mark.parametrize("length, lines", [
    (20, ["x" * 20]),
    (21, ["x" * 19 + "-", "xx"]),
    # The rest is as long as the line, so it is not cut again.
    (39, ["x" * 19 + "-", "x" * 20]),
    (40, ["x" * 19 + "-", "x" * 19 + "-", "xx"]),
])
def test_pieces_by_length_of_word(length, lines):
    assert narrow("x" * length).splitlines() == lines


def test_word_with_its_own_hyphen_at_the_cut():
    word = "a" * 18 + "-" + "b" * 5
    assert narrow(word) == "a" * 18 + "--\n" + "b" * 5 + "\n"


def test_word_in_column_is_cut_to_the_column():
    # Two columns of 20 characters leave 8 for each.
    text = f".columns 2\n{'x' * 10}\n.next\ny\n.end"
    assert narrow(text) == f"{'x' * 7}-   y\nxxx\n"
