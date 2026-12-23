import pytest

import render


def test_part_without_lines_leaves_no_empty_line(monkeypatch):
    # A paragraph without words stands for any part that prints nothing.
    blocks = [[], ["one"], [], [], ["two"], []]
    monkeypatch.setattr(render, "split_blocks", lambda text, width: blocks)
    assert render.render("") == "one\n\ntwo\n"


PARAGRAPH = "aa bb cc dd ee ffffffff\n"


@pytest.mark.parametrize("alignment, printed", [
    ("left", "aa bb cc dd ee\nffffffff\n"),
    ("right", "      aa bb cc dd ee\n            ffffffff\n"),
    ("center", "   aa bb cc dd ee\n      ffffffff\n"),
    ("justify", "aa   bb   cc  dd  ee\nffffffff\n"),
])
def test_paragraph_is_aligned(alignment, printed):
    text = f".align {alignment}\n{PARAGRAPH}"
    assert render.render(text, width=20) == printed


def test_alignment_holds_until_the_next_one():
    text = "a\n.align right\nb\n\nc\n.align center\n.align left\nd\n"
    assert render.render(text, width=20) == (
        "a\n\n" + " " * 19 + "b\n\n" + " " * 19 + "c\n\nd\n"
    )


def test_every_paragraph_keeps_its_own_last_line_when_justified():
    text = ".align justify\na b\n\nc d\n"
    assert render.render(text, width=20) == "a b\n\nc d\n"


@pytest.mark.parametrize("alignment", ["right", "center", "justify"])
def test_only_paragraphs_are_aligned(alignment):
    others = "# A b\n## C\n### D\n.rule\n- " + PARAGRAPH + "goes on\n"
    aligned = render.render(f".align {alignment}\n{others}", width=20)
    assert aligned == render.render(others, width=20)


@pytest.mark.parametrize("text", [".align right", ".align left\n.align center"])
def test_align_prints_nothing(text):
    assert render.render(text) == ""


def test_numbered_lists_are_printed():
    text = "+ wash\n  + hands\n  - face\n  + feet\n+ eat\n  + bread\n"
    assert render.render(text) == (
        "1. wash\n  1. hands\n  - face\n  2. feet\n2. eat\n  1. bread\n"
    )


def test_every_list_is_numbered_from_one():
    text = "+ a\n\n+ b\n.rule\n+ c\n.box\nintro\n+ d\nmore\n+ e\n.end\n+ f\n"
    assert render.render(text, width=20) == (
        "1. a\n\n1. b\n\n" + "-" * 20 + "\n\n1. c\n\n"
        "+------------------+\n"
        "| intro            |\n"
        "|                  |\n"
        "| 1. d more        |\n"
        "| 2. e             |\n"
        "+------------------+\n\n"
        "1. f\n"
    )


def test_further_lines_start_under_the_first_word_of_their_item():
    text = "+ a\n" * 9 + "+ " + "b" * 16 + " c\n"
    assert render.render(text, width=20).endswith(
        "9. a\n10. " + "b" * 16 + "\n    c\n"
    )


def test_cut_word_of_the_example():
    text = "see abcdefghijklmnopqrstuvwxyz now"
    assert render.render(text, width=20) == (
        "see\nabcdefghijklmnopqrs-\ntuvwxyz now\n")


@pytest.mark.parametrize("alignment, last", [
    ("left", "x" * 7),
    ("right", " " * 13 + "x" * 7),
    ("center", " " * 6 + "x" * 7),
    ("justify", "x" * 7),
])
def test_cut_word_is_aligned(alignment, last):
    text = f".align {alignment}\n" + "x" * 26
    assert render.render(text, width=20) == "x" * 19 + "-\n" + last + "\n"


@pytest.mark.parametrize("text, expected", [
    (".box\n" + "x" * 17 + "\n.end",
     ["| " + "x" * 15 + "- |", "| xx" + " " * 14 + " |"]),
    (".columns 2\n" + "x" * 10 + "\n.next\ny\n.end",
     ["x" * 8 + "-   y", "xx"]),
])
def test_word_is_cut_inside_blocks(text, expected):
    lines = render.render(text, width=21 if ".columns" in text else 20).splitlines()
    assert [line for line in lines if not line.startswith("+")] == expected
