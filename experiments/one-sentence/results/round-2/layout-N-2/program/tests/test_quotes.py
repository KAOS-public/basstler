import pytest

from test_render import run


def narrow(text):
    return run(text, "render", "--width", "24")


def printed(text):
    result = narrow(text)
    assert result.returncode == 0
    return result.stdout.splitlines()


def signature(author):
    """The author line in a quote of width 24."""
    return "> " + f"-- {author}".rjust(22)


def test_example_of_the_requirement():
    text = ".quote Ada\nNumbers are not the only thing.\n.end"
    assert narrow(text).stdout == (
        "> Numbers are not the\n"
        "> only thing.\n"
        ">                 -- Ada\n"
    )


def test_quote_without_author():
    assert printed(".quote\ntext\n.end") == ["> text"]


def test_author_without_content():
    assert printed(".quote Ada\n\n.end") == [signature("Ada")]


def test_empty_quote_prints_nothing():
    assert printed("a\n.quote\n.end\nb") == ["a", "", "b"]


def test_quote_is_its_own_part():
    assert printed("a\n.quote\nq\n.end\nb") == ["a", "", "> q", "", "b"]


def test_content_is_two_narrower():
    text = f".quote\n{'w' * 23}\n.rule\n.end"
    assert printed(text) == [
        "> " + "w" * 21 + "-", "> ww", ">", "> " + "-" * 22,
    ]


def test_empty_lines_of_verbatim_text_become_a_lone_mark():
    text = ".quote\n.verbatim\n\n  x\n\n.end\n.end"
    assert printed(text) == [">", ">   x", ">"]


@pytest.mark.parametrize("author, shown", [
    ("a \t  b", "a b"),
    ("x" * 19, "x" * 19),
    ("x" * 20, "x" * 16 + "..."),
])
def test_author(author, shown):
    assert printed(f".quote {author}\n.end") == [signature(shown)]


def test_author_takes_values():
    assert printed(".set who Ada\n.quote {who}\n.end") == [signature("Ada")]


def test_quote_in_quote():
    text = ".quote A\n.quote B\nq\n.end\n.end"
    assert printed(text) == [
        "> > q",
        "> > " + "-- B".rjust(20),
        signature("A"),
    ]


def test_settings_are_undone_at_the_end():
    text = ".quote\n.align right\na\n.end\nb"
    assert printed(text) == ["> " + "a".rjust(22), "", "b"]


@pytest.mark.parametrize("text, error", [
    (".quote A", "line 1: not closed: .quote"),
    (".quote\n" * 9 + ".foo", "line 9: too narrow"),
])
def test_error(text, error):
    result = narrow(text)
    assert result.returncode == 1
    assert result.stdout == error + "\n"
