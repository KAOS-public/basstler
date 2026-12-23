import pytest

from helpers import error_of, printed


def test_lists_the_headings_that_follow():
    assert printed(".toc\n# Start\n## First steps") == [
        "Start", "  First steps", "",
        "Start", "=====", "",
        "First steps", "-----------"]


def test_lists_headings_before_and_after_it():
    assert printed("### a\n.toc\n### b")[2:4] == ["    a", "    b"]


def test_lists_headings_inside_blocks_in_input_order():
    text = (".toc\n.columns 2\n.box\n# a\n.end\n## b\n.next\n# c\n.end\n# d")
    assert printed(text)[:4] == ["a", "  b", "c", "d"]


def test_toc_inside_a_box_makes_room_for_all_lines():
    assert printed(".box\n.toc\n.end\n### a\n### b", 12)[:4] == [
        "+----------+", "|     a    |", "|     b    |", "+----------+"]


@pytest.mark.parametrize("argument, lines", [
    ("1", ["a"]),
    ("2", ["a", "  b"]),
    ("3", ["a", "  b", "    c"]),
    ("", ["a", "  b", "    c"]),
])
def test_argument_limits_the_levels(argument, lines):
    output = printed(f".toc {argument}\n# a\n## b\n### c")
    assert output[:output.index("")] == lines


@pytest.mark.parametrize("toc, rest", [(".toc", ""), (".toc 1", "## a")])
def test_nothing_to_list_prints_nothing(toc, rest):
    assert printed(f"x\n{toc}\n{rest}") == printed(f"x\n\n{rest}")


def test_full_title_is_listed_though_the_heading_is_shortened():
    text = ".toc\n.box\n# abcdefghijkl\n.end"
    output = printed(text, 14)
    assert output[0] == "abcdefghijkl"
    assert "| abcdefg... |" in output


def test_line_too_wide_for_its_place_is_shortened():
    assert printed(".toc\n## abcdefghij", 10)[0] == "  abcde..."


def test_values_are_those_at_the_heading():
    text = (".toc\n.set a one\n# {a}\n.box\n.set a two\n# {a}\n.end\n"
            "# {a}")
    assert printed(text)[:3] == ["one", "two", "one"]


def test_heading_like_lines_that_are_none_are_left_out():
    text = ".toc\n.verbatim\n# a\n.end\n.table\n# b\n.end"
    assert printed(text)[0] == "# a"


def test_alignment_does_not_move_the_list():
    assert printed(".align right\n.toc\n# a")[0] == "a"


@pytest.mark.parametrize("argument", ["0", "4", "a", "1 2", "02"])
def test_bad_argument(argument):
    assert error_of(f".toc {argument}") == "line 1: bad argument: .toc"


def test_first_error_is_reported():
    assert error_of(".toc\n# a\n.foo\n.toc 9") == (
        "line 3: unknown directive: .foo")
