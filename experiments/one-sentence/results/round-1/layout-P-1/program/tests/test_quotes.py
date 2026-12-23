import pytest

from helpers import error_of
from quotes import quote_lines
from render import render


def quoted(content, width=24, author=""):
    text = f".quote {author}\n{content}\n.end"
    return render(text, width).splitlines()


def test_quote_is_printed_as_in_the_requirement():
    text = ".quote Ada\nNumbers are not the only thing.\n.end\n"
    assert render(text, width=24) == (
        "> Numbers are not the\n"
        "> only thing.\n"
        ">                 -- Ada\n"
    )


def test_every_line_is_marked_and_empty_lines_get_only_the_sign():
    assert quote_lines("", ["a", "", "  b"], 20) == ["> a", ">", ">   b"]


@pytest.mark.parametrize("content", ["", "\n \n", ".align right",
                                     ".verbatim\n.end"])
def test_author_is_printed_without_content(content):
    assert quoted(content, author="Ada") == [">                 -- Ada"]


@pytest.mark.parametrize("content", ["", "\n \n", ".align right"])
def test_quote_without_content_and_author_prints_nothing(content):
    text = f"a\n.quote\n{content}\n.end\nb"
    assert render(text) == "a\n\nb\n"


def test_quote_is_a_part_of_the_output():
    assert render("a\n.quote\nb\n.end\nc") == "a\n\n> b\n\nc\n"


def test_content_is_laid_out_two_characters_narrower():
    content = "# A heading that is long\n.rule\n- one two three four five"
    assert quoted(content, width=20) == [
        "> A heading that ...",
        "> ==================",
        ">",
        "> ------------------",
        ">",
        "> - one two three",
        ">   four five",
    ]


def test_empty_verbatim_lines_get_only_the_sign():
    content = ".verbatim\n\n  x\n \t\n.end"
    assert quoted(content, author="A") == [
        ">", ">   x", ">", ">                   -- A",
    ]


def test_long_verbatim_line_stays_whole():
    line = "x" * 30
    assert quoted(f".verbatim\n{line}\n.end", author="A") == [
        f"> {line}", ">                   -- A",
    ]


@pytest.mark.parametrize("author, line", [
    ("a" * 15, "> -- " + "a" * 15),
    ("a" * 16, "> -- " + "a" * 12 + "..."),
])
def test_long_author_is_shortened(author, line):
    assert quoted("", width=20, author=author) == [line]


def test_author_has_single_spaces_and_values():
    text = ".set who Lovelace\n.quote  Ada \t {who} \n.end"
    assert render(text, width=20) == ">    -- Ada Lovelace\n"


def test_alignment_goes_into_a_quote_and_its_changes_end_there():
    text = ".align right\n.quote\na\n.align center\nb\n.end\nc"
    assert render(text, width=20).splitlines() == [
        "> " + " " * 17 + "a",
        ">",
        "> " + " " * 8 + "b",
        "",
        " " * 19 + "c",
    ]


def test_quote_in_a_box():
    assert render(".box\n.quote A\nb\n.end\n.end", width=20) == (
        "+------------------+\n"
        "| > b              |\n"
        "| >           -- A |\n"
        "+------------------+\n"
    )


def test_quotes_stand_in_quotes():
    text = ".quote A\n.quote B\nc\n.end\n.end"
    assert render(text, width=20).splitlines() == [
        "> > c",
        "> >             -- B",
        ">               -- A",
    ]


def test_quote_in_columns_ends_at_the_edge_of_its_column():
    text = ".columns 2\n.quote A\n.end\n.next\nx\n.end"
    assert render(text, width=23) == ">     -- A   x\n"


def test_headings_in_a_quote_are_listed():
    assert render(".toc\n.quote\n# T\n.end") == "T\n\n> T\n> =\n"


@pytest.mark.parametrize("text, message", [
    (".quote", "line 1: not closed: .quote"),
    (".quote\n.next\n.end", "line 2: no columns here"),
    (".box\n.box\n.box\n.quote\n.end", "line 4: too narrow"),
])
def test_errors(text, message):
    assert error_of(text, width=20) == message
