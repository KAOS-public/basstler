import pytest

from blocks import TextError
from render import render
from test_render import run


def test_example_with_author():
    text = ".quote Ada\nNumbers are not the only thing.\n.end\n"
    result = run(["render", "--width", "24"], text)
    printed = (
        b"> Numbers are not the\n> only thing.\n>                 -- Ada\n"
    )
    assert (result.returncode, result.stdout) == (0, printed)


def signed(author, width=20):
    """Return the line that names the author in a quote of the width."""
    return "> " + f"-- {author}".rjust(width - 2) + "\n"


def test_content_is_narrower_by_two():
    text = ".quote\n" + "x" * 19 + "\n.rule\n.end"
    printed = f"> {'x' * 17}-\n> xx\n>\n> {'-' * 18}\n"
    assert render(text, 20) == printed


def test_without_author():
    assert render(".quote\na\n\n\nb\n.end", 20) == "> a\n>\n> b\n"


@pytest.mark.parametrize("content", ["", "\n \t\n", ".align right\n"])
def test_author_is_printed_without_content(content):
    assert render(f".quote Ada\n{content}\n.end", 20) == signed("Ada")


@pytest.mark.parametrize("content", ["", "\n\n", ".verbatim\n.end\n"])
def test_nothing_to_print(content):
    assert render(f"a\n.quote\n{content}\n.end\nb", 20) == "a\n\nb\n"


def test_quote_is_a_part_of_its_own():
    text = "a\n.quote B\nq\n.end\nc"
    assert render(text, 20) == "a\n\n> q\n" + signed("B") + "\nc\n"


def test_blanks_in_author_become_one_space():
    assert render(".quote  A \t B \r\n.end", 20) == signed("A B")


def test_author_from_a_value_set_before():
    text = ".set a Ada\n.quote {a}\n.set a Bob\n{a}\n.end"
    assert render(text, 20) == "> Bob\n" + signed("Ada")


@pytest.mark.parametrize("author, shown", [
    ("x" * 15, "-- " + "x" * 15),
    ("x" * 16, "-- " + "x" * 12 + "..."),
])
def test_long_author(author, shown):
    assert render(f".quote {author}\n.end", 20) == f"> {shown}\n"


def test_alignment_applies_inside_and_is_undone():
    text = ".align right\n.quote\nr\n.align left\nl\n.rule\nl\n.end\nz"
    printed = render(text, 20).split("\n")
    assert printed[0] == "> " + " " * 17 + "r"
    assert printed[2] == "> l"
    assert printed[-2] == " " * 19 + "z"


def test_verbatim_lines_inside():
    text = ".quote\n.verbatim\n\n  a\n \t\n" + "x" * 30 + "\n.end\n.end"
    assert render(text, 20) == f">\n>   a\n>\n> {'x' * 30}\n"


def test_quote_in_quote():
    text = ".quote A\n.quote B\nq\n.end\n.end"
    inner = "> > q\n> " + signed("B", 18)
    assert render(text, 20) == inner + signed("A")


def test_heading_inside_is_listed():
    text = ".toc\n.quote\n# h\n.end"
    assert render(text, 20) == "h\n\n> h\n> =\n"


@pytest.mark.parametrize("width, fits", [(10, True), (9, False)])
def test_needs_eight_characters(width, fits):
    text = ".quote A\n.end"
    if fits:
        assert render(text, width)
    else:
        with pytest.raises(TextError, match="^line 1: too narrow$"):
            render(text, width)


@pytest.mark.parametrize("text, message", [
    ("a\n.quote\nb", "line 2: not closed: .quote"),
    (".quote\n.end\n.end", "line 3: nothing to end"),
    (".quote\n.next\n.end", "line 2: no columns here"),
])
def test_errors(text, message):
    with pytest.raises(TextError, match=f"^{message}$"):
        render(text)
