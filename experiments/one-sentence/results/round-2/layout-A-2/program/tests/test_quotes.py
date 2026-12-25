import pytest

from directives import TextError
from layout import render


def test_example():
    text = ".quote Ada\nNumbers are not the only thing.\n.end"
    assert render(text, 24) == [
        "> Numbers are not the",
        "> only thing.",
        ">                 -- Ada",
    ]


def test_without_author_no_line_follows():
    assert render(".quote\na\n.end") == ["> a"]


def test_empty_lines_become_a_single_mark():
    text = ".quote\na\n\nb\n.verbatim\n\n.end\n.end"
    assert render(text) == ["> a", ">", "> b", ">", ">"]


def test_author_without_content():
    assert render(".quote Ada\n.end", 12) == [">     -- Ada"]


def test_neither_content_nor_author_prints_nothing():
    assert render(".quote\n\n.end") == []
    assert render("a\n.quote\n.end\nb") == ["a", "", "b"]


def test_quote_is_a_part_of_its_own():
    assert render("a\n.quote B\nc\n.end\nd", 10) == [
        "a", "", "> c", ">     -- B", "", "d"]


def test_author_words_are_separated_by_one_space():
    assert render(".quote  A \t B \n.end", 12) == [">     -- A B"]


def test_value_in_author():
    assert render(".set who Ada\n.quote {who}\n.end", 12) == [
        ">     -- Ada"]


@pytest.mark.parametrize("author, line", [
    ("a" * 7, "> -- " + "a" * 7),
    ("a" * 8, "> -- aaaa..."),
])
def test_long_author_is_shortened(author, line):
    assert render(f".quote {author}\n.end", 12) == [line]


def test_quotes_in_quotes():
    text = ".quote\n.quote B\na\n\nc\n.end\n.end"
    assert render(text, 12) == [
        "> > a", "> >", "> > c", "> >     -- B"]


def test_setting_inside_ends_with_the_quote():
    text = ".quote\n.align right\na\n.end\nb"
    assert render(text, 12) == [">          a", "", "b"]


@pytest.mark.parametrize("text, width, message", [
    (".quote", 20, "line 1: not closed: .quote"),
    ("a\n.quote\n.end", 9, "line 2: too narrow"),
    (".quote\n.next\n.end", 20, "line 2: no columns here"),
])
def test_errors(text, width, message):
    with pytest.raises(TextError) as error:
        render(text, width)
    assert str(error.value) == message
