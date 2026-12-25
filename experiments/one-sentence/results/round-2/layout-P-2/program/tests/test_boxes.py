import pytest

from render import render
from test_directives import assert_text_error
from test_render import run


def edge(width):
    return "+" + "-" * (width - 2) + "+"


def row(text, width):
    return f"| {text.ljust(width - 4)} |"


def boxed(rows, width=20, top=None):
    lines = [top or edge(width), *(row(r, width) for r in rows), edge(width)]
    return "".join(line + "\n" for line in lines)


def test_example():
    result = run(["render", "--width", "20"], ".box Title\ntext\n.end\n")
    printed = boxed(["text"], top="+- Title ----------+")
    assert (result.returncode, result.stdout) == (0, printed.encode())


@pytest.mark.parametrize("width", [20, 60, 200])
def test_box_fills_the_width(width):
    assert render(".box\n.end", width) == f"{edge(width)}\n" * 2


@pytest.mark.parametrize("content", ["", "\n \t\n", ".align right"])
def test_box_without_printed_content_is_two_lines(content):
    assert render(f".box\n{content}\n.end", 20) == f"{edge(20)}\n" * 2


@pytest.mark.parametrize("title, top", [
    ("  a \t b ", "+- a b ------------+"),
    ("t" * 14, "+- " + "t" * 14 + " -+"),
    ("t" * 15, "+- " + "t" * 15 + " +"),
    ("t" * 16, "+- " + "t" * 12 + "... +"),
])
def test_title(title, top):
    assert render(f".box {title}\n.end", 20) == f"{top}\n{edge(20)}\n"


def test_content_is_narrower_by_four():
    text = ".box\n" + "x" * 17 + "\n.rule\n# " + "h" * 17 + "\n.end"
    heading = "h" * 13 + "..."
    rows = ["x" * 15 + "-", "xx", "", "-" * 16, "", heading, "=" * 16]
    assert render(text, 20) == boxed(rows)


def test_list_and_alignment_inside():
    text = ".align right\n.box\np\n- a\n.end"
    assert render(text, 20) == boxed([" " * 15 + "p", "", "- a"])


def test_box_is_a_part_of_its_own():
    empty = f"{edge(20)}\n" * 2
    assert render("a\n.box\n.end\n.box\n.end\nb", 20) == (
        f"a\n\n{empty}\n{empty}\nb\n"
    )


def test_box_in_box():
    text = ".box\na\n.box In\nb\n.end\nc\n.end"
    inner = ["+- In ---------+", row("b", 16), edge(16)]
    assert render(text, 20) == boxed(["a", "", *inner, "", "c"])


def test_settings_are_undone_at_end():
    text = ".align right\n.box\n.align left\na\n.end\nb"
    assert render(text, 20) == boxed(["a"]) + "\n" + " " * 19 + "b\n"


def test_settings_of_inner_box_are_undone():
    text = ".box\n.box\n.align right\n.end\na\n.end"
    assert render(text, 20) == boxed([edge(16), edge(16), "", "a"])


@pytest.mark.parametrize("text, message", [
    (".end", "line 1: nothing to end"),
    ("a\n\n.box\n.end\n.end", "line 5: nothing to end"),
    ("a\n.box\nb", "line 2: not closed: .box"),
    (".box\n.box\n.end", "line 1: not closed: .box"),
    ("a\n.box\n.box T", "line 3: not closed: .box"),
    (".box\n.end x", "line 2: bad argument: .end"),
    (".box\n.foo", "line 2: unknown directive: .foo"),
])
def test_errors(text, message):
    assert_text_error(text, message)


def test_boxes_down_to_eight_characters():
    text = ".box\n" * 3 + "x" * 8 + "\n" + ".end\n" * 3
    assert "| | | xxxxxxxx | | |\n" in render(text, 20)


@pytest.mark.parametrize("text, line", [
    (".box\n" * 4 + ".foo", 4),
    (".box\n.box\n.box\n- abc\n.foo", 4),
    (".box\n.box\np\n    - abc\n.foo", 4),
])
def test_too_narrow(text, line):
    result = run(["render", "--width", "20"], text)
    expected = f"line {line}: too narrow\n".encode()
    assert (result.returncode, result.stdout) == (1, expected)


@pytest.mark.parametrize("indent", ["", "  ", "    "])
def test_item_needs_eight_characters(indent):
    # The text of the box is 8 characters wider than the marker.
    width = len(indent) + 2 + 8 + 4
    assert render(f".box\n{indent}- a\n.end", width)
    with pytest.raises(Exception, match="^line 2: too narrow$"):
        render(f".box\n{indent}- a\n.end", width - 1)


@pytest.mark.parametrize("width, fits", [(12, True), (11, False)])
def test_box_needs_eight_characters(width, fits):
    if fits:
        assert render(".box\n.end", width)
    else:
        with pytest.raises(Exception, match="^line 1: too narrow$"):
            render(".box\n.end", width)


def test_deepest_nesting():
    text = ".box\n" * 48 + ".end\n" * 48
    assert len(render(text, 200).splitlines()) == 96


def test_quote_in_box():
    text = ".box\n.quote A\nq\n.end\n.end"
    rows = ["> q", "> " + "-- A".rjust(14)]
    assert render(text, 20) == boxed(rows)


def test_box_in_quote():
    text = ".quote\n.box\n.end\n.end"
    assert render(text, 20) == f"> {edge(18)}\n" * 2
