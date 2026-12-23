import pytest

from boxes import box_lines
from render import render


def test_box_without_title_has_equal_lines():
    assert box_lines("", ["ab"], 12) == [
        "+----------+",
        "| ab       |",
        "+----------+",
    ]


@pytest.mark.parametrize("title, top", [
    ("Title", "+- Title ----------+"),
    ("a" * 14, "+- " + "a" * 14 + " -+"),
    ("a" * 15, "+- " + "a" * 15 + " +"),
    ("a" * 16, "+- " + "a" * 12 + "... +"),
])
def test_title_stands_in_the_top_line(title, top):
    assert box_lines(title, [], 20) == [top, "+" + "-" * 18 + "+"]


def test_box_is_printed_as_in_the_requirement():
    assert render(".box Title\ntext\n.end\n", width=20) == (
        "+- Title ----------+\n"
        "| text             |\n"
        "+------------------+\n"
    )


@pytest.mark.parametrize("content", ["", "\n \n", ".align right\n"])
def test_box_without_printed_content_is_two_lines(content):
    line = "+" + "-" * 18 + "+\n"
    assert render(f".box\n{content}.end", width=20) == line * 2


def test_box_is_a_part_of_the_output():
    assert render("a\n.box\n.end\nb", width=12) == (
        "a\n\n+----------+\n+----------+\n\nb\n"
    )


def test_content_is_laid_out_four_characters_narrower():
    text = (".box\n# A heading that is long\n.rule\n- one two three four\n\n"
            + "x" * 17 + "\n.end")
    assert render(text, width=20).splitlines() == [
        "+------------------+",
        "| A heading tha... |",
        "| ================ |",
        "|                  |",
        "| ---------------- |",
        "|                  |",
        "| - one two three  |",
        "|   four           |",
        "|                  |",
        "| xxxxxxxxxxxxxxx- |",
        "| xx               |",
        "+------------------+",
    ]


def test_boxes_stand_in_boxes():
    assert render(".box A\n.box B\nc\n.end\n.end", width=20) == (
        "+- A --------------+\n"
        "| +- B ----------+ |\n"
        "| | c            | |\n"
        "| +--------------+ |\n"
        "+------------------+\n"
    )


def test_alignment_goes_into_a_box_and_its_changes_end_there():
    text = (".align right\n.box\na\n.align center\nb\n.box\nc\n"
            ".align left\n.end\nd\n.end\ne")
    assert render(text, width=20).splitlines() == [
        "+------------------+",
        "|                a |",
        "|                  |",
        "|        b         |",
        "|                  |",
        "| +--------------+ |",
        "| |      c       | |",
        "| +--------------+ |",
        "|                  |",
        "|        d         |",
        "+------------------+",
        "",
        " " * 19 + "e",
    ]
