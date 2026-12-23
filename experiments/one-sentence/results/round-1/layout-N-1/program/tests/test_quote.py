import pytest

from helpers import error_of, printed


def author_line(text, width=20):
    """Return the line that names an author, given as it is to be printed."""
    return "> " + text.rjust(width - 2)


def test_prints_the_example():
    text = ".quote Ada\nNumbers are not the only thing.\n.end"
    assert printed(text, width=24) == [
        "> Numbers are not the", "> only thing.", "> " + " " * 16 + "-- Ada"]


def test_marks_empty_lines_with_the_sign_alone():
    assert printed(".quote\na\n\nb\n.end") == ["> a", ">", "> b"]


def test_keeps_the_empty_lines_of_verbatim_text():
    text = ".quote\n.verbatim\n\n  x\n\n.end\n.end"
    assert printed(text) == [">", ">   x", ">"]


def test_lays_out_the_content_two_characters_narrower():
    assert printed(".quote\n.rule\n.end", width=20) == ["> " + "-" * 18]


@pytest.mark.parametrize("content", ["", "\n\n", ".align right\n"])
def test_names_the_author_of_a_quote_without_content(content):
    text = f".quote Ada\n{content}.end"
    assert printed(text, width=20) == [author_line("-- Ada")]


def test_a_quote_without_content_and_author_prints_nothing():
    assert printed("a\n.quote\n.end\nb") == ["a", "", "b"]


@pytest.mark.parametrize("author, shown", [
    (" \t Ada \t  Lovelace ", "-- Ada Lovelace"),
    (" " + "x" * 15, "-- " + "x" * 15),
    (" " + "x" * 16, "-- " + "x" * 12 + "..."),
])
def test_prints_the_author_on_one_line(author, shown):
    assert printed(f".quote{author}\n.end", width=20) == [author_line(shown)]


def test_puts_values_into_the_author():
    text = ".set who Ada\n.quote {who}\n.end"
    assert printed(text, width=20) == [author_line("-- Ada")]


def test_a_quote_is_a_part_and_ends_a_paragraph():
    assert printed("a\n.quote\nb\n.end\nc") == ["a", "", "> b", "", "c"]


def test_quotes_nest():
    text = ".quote A\n.quote B\nx\n.end\n.end"
    assert printed(text, width=20) == [
        "> > x", "> " + author_line("-- B", width=18),
        author_line("-- A")]


def test_settings_are_undone_at_the_end():
    text = ".quote\n.align right\na\n.end\nb"
    assert printed(text, width=20) == [">" + " " * 18 + "a", "", "b"]


def test_lists_the_headings_inside():
    assert printed(".toc\n.quote\n# T\n.end") == ["T", "", "> T", "> ="]


@pytest.mark.parametrize("text, message", [
    (".quote A\nb", "line 1: not closed: .quote"),
    (".quote\n.next\n.end", "line 2: no columns here"),
])
def test_reports_errors(text, message):
    assert error_of(text) == message


def test_a_quote_may_leave_8_characters_but_not_fewer():
    text = ".quote\n" * 6 + ".end\n" * 6
    assert printed(text, width=20) == []
    assert error_of(text, width=19) == "line 6: too narrow"
