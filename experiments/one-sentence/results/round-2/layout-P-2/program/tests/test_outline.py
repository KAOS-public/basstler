import pytest

from outline import outline
from test_columns import columns
from test_render import run


def test_example():
    result = run(["outline"], "Hello.\n# Start\n## First steps\n")
    printed = b"2: Start\n3:   First steps\n"
    assert (result.returncode, result.stdout) == (0, printed)


@pytest.mark.parametrize("text", [
    "", "a\nb", ".toc\n.rule", "#### a\n#\n # b",
    ".verbatim\n# a\n.end\n.table\n# b\n.end", ".note n # a\nx[^n]",
])
def test_text_without_headings_prints_nothing(text):
    result = run(["outline"], text)
    assert (result.returncode, result.stdout) == (0, b"")


def test_levels_and_no_empty_lines():
    text = "### a\n\n\n#  b \t c\n## d"
    assert outline(text) == "1:     a\n4: b c\n5:   d\n"


def test_headings_in_blocks_in_order_of_input():
    text = (
        ".toc\n.box\n# a\n.quote\n## b\n.end\n.end\n"
        + columns(2, "# c", "## d") + "\n# e"
    )
    lines = outline(text).splitlines()
    assert [line.split()[-1] for line in lines] == ["a", "b", "c", "d", "e"]
    assert lines[:2] == ["3: a", "5:   b"]
    assert lines[-1] == f"{text.count(chr(10)) + 1}: e"


def test_title_is_as_in_contents_with_values_and_numbers():
    text = ".set h ## {{x}\n.numbering on\n# A[^n]\n{h}\n.note n t"
    assert outline(text) == "3: 1 A[^n]\n4:   1.1 {x}\n"


@pytest.mark.parametrize("length, printed", [
    (15, "x" * 15), (16, "x" * 12 + "..."),
])
def test_line_with_number_has_the_full_width(length, printed):
    text = ".box\n## " + "x" * length + "\n.end"
    result = run(["outline", "--width", "20"], text)
    assert result.stdout.decode() == f"2:   {printed}\n"


def test_width_is_60_without_option():
    assert outline("# " + "x" * 60) == "1: " + "x" * 54 + "...\n"


@pytest.mark.parametrize("text", [
    "# a\n.foo", "# a\n.box", ".end", "a[^n]", "{v}", ".toc 4",
    ".box\n.box\n.box\n.box\n.end\n.end\n.end\n.end",
    ".table\na|b|c|d|e|f|g|h\n.end",
    ".note n x\n.note n y",
])
def test_refuses_what_render_refuses(text):
    arguments = ["--width", "20"]
    rendered = run(["render", *arguments], text)
    outlined = run(["outline", *arguments], text)
    assert rendered.returncode == 1
    assert (outlined.returncode, outlined.stdout) == (1, rendered.stdout)


@pytest.mark.parametrize("arguments, message", [
    (["--page", "20"], "unknown option: --page"),
    (["--width", "19"], "bad value: --width: 19"),
    (["--width"], "missing value: --width"),
])
def test_wrong_arguments(arguments, message):
    result = run(["outline", *arguments], "# a")
    assert result.returncode == 2
    assert result.stdout == f"error: {message}\n".encode()
