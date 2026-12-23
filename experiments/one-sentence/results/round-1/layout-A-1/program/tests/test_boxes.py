import pytest

from test_render import render, run

EDGE = "+" + "-" * 18 + "+"


def narrow(text):
    return render(text, "--width", "20").splitlines()


def row(text):
    return f"| {text:<16} |"


def test_box():
    assert narrow(".box Title\ntext\n.end") == [
        "+- Title ----------+",
        "| text             |",
        EDGE,
    ]


@pytest.mark.parametrize("width", [20, 60, 200])
def test_empty_box_is_two_lines_that_fill_the_width(width):
    edge = "+" + "-" * (width - 2) + "+"
    printed = render(".box\n\n.align right\n.end", "--width", str(width))
    assert printed == f"{edge}\n{edge}\n"


@pytest.mark.parametrize(
    "title, top",
    [
        ("  a \t  b  ", "+- a b ------------+"),
        ("a" * 14, f"+- {'a' * 14} -+"),
        ("a" * 15, f"+- {'a' * 15} +"),
        ("a" * 16, f"+- {'a' * 12}... +"),
    ],
)
def test_title(title, top):
    assert narrow(f".box {title}\n.end") == [top, EDGE]


def test_content_is_laid_out_four_narrower_and_set_apart():
    text = f"a\n.box\n# {'h' * 17}\n{'b' * 17}\n.rule\n- c\n.end\nd"
    assert narrow(text) == [
        "a",
        "",
        EDGE,
        row("h" * 13 + "..."),
        row("=" * 16),
        row(""),
        row("b" * 15 + "-"),
        row("bb"),
        row(""),
        row("-" * 16),
        row(""),
        row("- c"),
        EDGE,
        "",
        "d",
    ]


def test_boxes_in_boxes():
    assert narrow(".box\n.box\nx\n.end\n.end") == [
        EDGE,
        row("+" + "-" * 14 + "+"),
        row("| x            |"),
        row("+" + "-" * 14 + "+"),
        EDGE,
    ]


@pytest.mark.parametrize("line", [".box", ".end"])
def test_box_lines_end_paragraphs_and_lists(line):
    text = f".box\n- a\n{line}\n- b\n.end"
    text += "\n.end" if line == ".box" else ""
    text = text if line == ".box" else f".box\n{text}"
    printed = render(text)
    assert "- a - b" not in printed
    assert printed.index("- a") < printed.index("- b")


def test_alignment_is_inherited_and_restored():
    text = ".align right\n.box\na\n.align left\nb\n\nc\n.end\nd"
    assert narrow(text) == [
        EDGE,
        f"| {'a':>16} |",
        row(""),
        row("b"),
        row(""),
        row("c"),
        EDGE,
        "",
        f"{'d':>20}",
    ]


def test_alignment_set_inside_is_undone():
    assert narrow(".box\n.align right\n.end\nd")[-1] == "d"


def assert_error(text, message, width=20):
    result = run(text, "render", "--width", str(width))
    assert result.returncode == 1
    assert result.stdout.decode().splitlines() == [message]


@pytest.mark.parametrize(
    "text, message",
    [
        (".end", "line 1: nothing to end"),
        (".box\n.end\n\n\n.end", "line 5: nothing to end"),
        ("a\n.box\nb", "line 2: not closed: .box"),
        (".box\n.box", "line 2: not closed: .box"),
        (".box\n.box\n.end", "line 1: not closed: .box"),
        (".box\n.foo", "line 2: unknown directive: .foo"),
        (".end x", "line 1: bad argument: .end"),
    ],
)
def test_block_errors(text, message):
    assert_error(text, message)


def test_box_with_room_for_eight_characters():
    assert render(".box\n" * 3 + ".end\n" * 3, "--width", "20")


def test_box_too_narrow_is_reported_at_its_first_line():
    assert_error(".box\n" * 4 + ".foo", "line 4: too narrow")
    # 23 characters leave 7 inside the fourth box.
    assert_error(".box\n" * 4, "line 4: too narrow", width=23)


@pytest.mark.parametrize("boxes, level", [(2, 3), (3, 1)])
def test_item_with_room_for_too_little(boxes, level):
    # The text of the item gets 20 - 4 * boxes - 2 * level characters.
    start = ".box\n" * boxes
    item = "  " * (level - 1) + "- a"
    assert_error(f"{start}{item}\n.foo", f"line {boxes + 1}: too narrow")


@pytest.mark.parametrize("boxes, level", [(2, 2), (2, 3), (3, 1)])
def test_item_with_just_enough_room(boxes, level):
    width = 8 + 4 * boxes + 2 * level
    item = "  " * (level - 1) + "- " + "a" * 8
    text = ".box\n" * boxes + item + "\n" + ".end\n" * boxes
    assert "- " + "a" * 8 in render(text, "--width", str(width))
