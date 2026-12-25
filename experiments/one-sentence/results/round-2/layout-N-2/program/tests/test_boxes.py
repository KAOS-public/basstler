import pytest

from test_render import rendered, run


def narrow(text):
    return run(text, "render", "--width", "20")


def box(*lines, title=None, width=20):
    edge = "+" + "-" * (width - 2) + "+"
    top = edge
    if title:
        top = f"+- {title} " + "-" * (width - 5 - len(title)) + "+"
    body = [f"| {line:<{width - 4}} |" for line in lines]
    return "".join(line + "\n" for line in [top, *body, edge])


def test_box_with_title():
    assert narrow(".box Title\ntext\n.end").stdout == (
        "+- Title ----------+\n"
        "| text             |\n"
        "+------------------+\n"
    )


def test_box_fills_the_default_width():
    assert rendered(".box\na\n.end") == box("a", width=60)


def test_empty_box_is_two_lines():
    assert narrow(".box\n\n.align right\n.end").stdout == box()


@pytest.mark.parametrize("title, printed", [
    ("a \t  b", "a b"),
    ("x" * 15, "x" * 15),
    ("x" * 16, "x" * 12 + "..."),
])
def test_title(title, printed):
    assert narrow(f".box {title}\n.end").stdout == box(title=printed)


def test_content_is_laid_out_narrower():
    text = f".box\n# {'h' * 17}\n{'w' * 18}\n\n- a\n.rule\n.end"
    assert narrow(text).stdout == box(
        "h" * 13 + "...", "=" * 16, "", "w" * 15 + "-", "www", "", "- a", "",
        "-" * 16,
    )


def test_box_is_its_own_part():
    text = "a\n.box\n.end\n.box\n.end\nb"
    assert narrow(text).stdout == f"a\n\n{box()}\n{box()}\nb\n"


def test_boxes_in_boxes():
    inner = box("a", title="in", width=16).splitlines()
    text = ".box\n.box in\na\n.end\nb\n.end"
    assert narrow(text).stdout == box(*inner, "", "b")


def test_alignment_is_taken_over_and_undone():
    text = (".align right\n.box\na\n.align center\nb\n\nc\n.end\nd\n"
            ".box\ne\n.end")
    pad = " " * 7
    assert narrow(text).stdout == "\n".join([
        box(" " * 15 + "a", "", pad + "b", "", pad + "c"),
        " " * 19 + "d\n",
        box(" " * 15 + "e"),
    ])


@pytest.mark.parametrize("text, error", [
    (".end", "line 1: nothing to end"),
    (".box\n.end\na\n\n.end", "line 5: nothing to end"),
    ("a\n.box", "line 2: not closed: .box"),
    ("a\n.box t\n.box\n", "line 2: not closed: .box"),
    (".box\n.end\n.box\n.box\n.end", "line 3: not closed: .box"),
    (".box\n.foo", "line 2: unknown directive: .foo"),
    (".box\n.end x", "line 2: bad argument: .end"),
    (".end x", "line 1: bad argument: .end"),
    (".end\n.foo", "line 1: nothing to end"),
    (".box\n" * 4 + ".foo", "line 4: too narrow"),
    (".box\n" * 2 + "  - a\n    - b\nc\n.foo", "line 4: too narrow"),
    (".box\n" * 3 + "    - a\n.foo", "line 4: too narrow"),
])
def test_error(text, error):
    result = narrow(text)
    assert result.returncode == 1
    assert result.stdout == error + "\n"


def test_least_room_is_enough():
    # Three boxes leave 8 characters; an item in two boxes leaves 8 at level 2.
    assert narrow(".box\n" * 3 + ".end\n" * 3).returncode == 0
    assert narrow(".box\n" * 2 + "  - a\n.end\n.end").returncode == 0
    assert narrow(".box\n" * 3 + "a\n" + ".end\n" * 3).returncode == 0
