import pytest

from test_boxes import EDGE, assert_error, narrow, row
from test_render import render


def quote(*lines, author=""):
    return "\n".join([f".quote {author}", *lines, ".end"])


def test_example():
    text = quote("Numbers are not the only thing.", author="Ada")
    assert render(text, "--width", "24") == (
        "> Numbers are not the\n"
        "> only thing.\n"
        ">                 -- Ada\n"
    )


def test_without_author():
    assert narrow(quote("text")) == ["> text"]


def test_author_without_content():
    assert narrow(quote(author="Ada")) == [f"> {'-- Ada':>18}"]
    assert narrow(quote("", author="Ada")) == [f"> {'-- Ada':>18}"]


def test_neither_content_nor_author_prints_nothing():
    assert render(quote()) == ""
    assert render(f"a\n{quote('', '')}\nb") == "a\n\nb\n"


def test_content_is_laid_out_two_narrower():
    assert narrow(quote("a" * 18)) == ["> " + "a" * 18]
    assert narrow(quote("a" * 19)) == ["> " + "a" * 17 + "-", "> aa"]
    assert narrow(quote(".rule")) == ["> " + "-" * 18]


def test_empty_lines_become_a_single_sign():
    assert narrow(quote("a", "", "b")) == ["> a", ">", "> b"]
    text = quote(".verbatim", "", "  x  ", "", ".end", author="A")
    assert narrow(text) == [">", ">   x", ">", f"> {'-- A':>18}"]


def test_quote_is_set_apart():
    printed = narrow(f"a\n{quote('q')}\nb")
    assert printed == ["a", "", "> q", "", "b"]


@pytest.mark.parametrize(
    "author, printed",
    [
        ("  Ada \t Lovelace ", "-- Ada Lovelace"),
        ("a" * 15, "-- " + "a" * 15),
        ("a" * 16, "-- " + "a" * 12 + "..."),
    ],
)
def test_author(author, printed):
    assert narrow(quote(author=author)) == [f"> {printed:>18}"]


def test_author_takes_values():
    text = ".set who Ada\n" + quote(author="{who}")
    assert narrow(text) == [f"> {'-- Ada':>18}"]


def test_alignment_is_inherited_but_does_not_move_the_author():
    text = ".align center\n" + quote("ab", ".align left", "c", author="A")
    assert narrow(text + "\nd") == [
        f">{'ab':>11}",
        ">",
        "> c",
        f"> {'-- A':>18}",
        "",
        f"{'d':>10}",
    ]


def test_quote_in_a_quote():
    text = quote(quote("x", author="B"), author="A")
    assert narrow(text) == [
        "> > x",
        f"> > {'-- B':>16}",
        f"> {'-- A':>18}",
    ]


def test_quote_in_a_box():
    assert narrow(f".box\n{quote('x', '', 'y')}\n.end") == [
        EDGE, row("> x"), row(">"), row("> y"), EDGE,
    ]


def test_table_in_a_quote_fits_the_narrower_room():
    text = quote(".table", "a" * 20, ".end")
    assert narrow(text)[0] == "> " + "a" * 15 + "..."


def test_headings_inside_are_listed():
    assert narrow(".toc\n" + quote("# H"))[0] == "H"


@pytest.mark.parametrize(
    "text, message",
    [
        (".quote Ada\na", "line 1: not closed: .quote"),
        (".quote\n.next\n.end", "line 2: no columns here"),
        (".columns 2\n.quote\n.next", "line 3: no columns here"),
    ],
)
def test_errors(text, message):
    assert_error(text, message, width=24)


def test_room_for_eight_characters():
    text = ".quote\n" * 6 + ".end\n" * 6
    assert render(text, "--width", "20") == ""
    assert_error(".quote\n" * 7, "line 7: too narrow")
