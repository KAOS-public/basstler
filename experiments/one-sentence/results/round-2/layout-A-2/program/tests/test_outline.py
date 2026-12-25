import pytest

from layout import render_outline
from test_width import run


def outlined(text, *options):
    result = run("outline", *options, text=text)
    return result.returncode, result.stdout


def test_example():
    assert outlined("Hello.\n# Start\n## First steps\n") == (
        0, "2: Start\n3:   First steps\n")


@pytest.mark.parametrize("text", [
    "", "words\n\n- item", ".toc\n.rule",
    ".verbatim\n# a\n.end\n.table\n# b\n.end",
])
def test_text_without_headings_prints_nothing(text):
    assert outlined(text) == (0, "")


def test_headings_in_blocks_in_input_order():
    text = (".columns 2\n.box\n### a\n.end\n.next\n.quote\n# b\n.end\n.end\n"
            "## c")
    assert render_outline(text) == ["3:     a", "7: b", "10:   c"]


def test_title_is_as_render_reads_it():
    text = (".numbering on\n.set v two   words\n#  a \t {v} [^x]\n"
            ".set h ## b\n{h}")
    assert render_outline(text) == ["3: 1 a two words [^x]", "5:   1.1 b"]


def test_toc_adds_no_headings():
    assert render_outline(".toc\n# a") == ["2: a"]


@pytest.mark.parametrize("length, printed", [
    (15, "1:   " + "a" * 15),
    (16, "1:   " + "a" * 12 + "..."),
])
def test_whole_line_has_the_full_width(length, printed):
    assert render_outline("## " + "a" * length, 20) == [printed]


def test_room_of_a_block_does_not_count():
    title = "a" * 30
    text = f".columns 2\n# {title}\n.end"
    assert render_outline(text, 40) == [f"2: {title}"]


def test_width_option():
    text = "# " + "a" * 100
    assert outlined(text) == (0, "1: " + "a" * 54 + "...\n")
    assert outlined(text, "--width", "20") == (0, "1: " + "a" * 14 + "...\n")


@pytest.mark.parametrize("text", [
    "# a\n.foo", "# a\n{x}", "# a\n.box", "# a\n[^x]",
    "# a\n.columns 3\n.end", ".note n w\n# a\n.columns 2\n- [^n]\n.end",
    ".table\na|b|c|d|e|f|g|h|i|j|k\n.end",
])
def test_refuses_what_render_refuses(text):
    rendered = run("render", "--width", "20", text=text)
    assert rendered.returncode == 1
    assert outlined(text, "--width", "20") == (1, rendered.stdout)


@pytest.mark.parametrize("arguments, message", [
    (["--page", "20"], "unknown option: --page"),
    (["--width", "19"], "bad value: --width: 19"),
    (["--width"], "missing value: --width"),
])
def test_only_option_is_width(arguments, message):
    assert outlined("", *arguments) == (2, f"error: {message}\n")
