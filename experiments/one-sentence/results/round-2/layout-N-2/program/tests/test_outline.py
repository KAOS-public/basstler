import pytest

from test_render import assert_error, run


def outlined(text, *arguments):
    result = run(text, "outline", *arguments)
    assert result.returncode == 0
    return result.stdout


def test_example():
    text = "Hello.\n# Start\n## First steps\n"
    assert outlined(text) == "2: Start\n3:   First steps\n"


@pytest.mark.parametrize("text", [
    "", "text\n\n#### no\n- item\n.rule", ".verbatim\n# a\n.end",
    ".table\n# b\n.end", ".toc",
])
def test_without_headings_nothing_is_printed(text):
    assert outlined(text) == ""


def test_headings_in_blocks_in_input_order_with_their_lines():
    text = (".box\n# a\n.end\n\n.columns 2\n## b\n.next\n.quote\n### c\n"
            ".end\n.end")
    assert outlined(text) == "2: a\n6:   b\n9:     c\n"


def test_title_has_values_and_number():
    text = ".set v  Tea\n.numbering on\n# {v}   and\t{{v}\n## [^x]"
    assert outlined(text) == "3: 1 Tea and {v}\n4:   1.1 [^x]\n"


@pytest.mark.parametrize("arguments, width", [
    ((), 60), (("--width", "20"), 20), (("--width", "200"), 200),
])
def test_whole_line_has_the_full_width(arguments, width):
    fitting = "x" * (width - 5)
    text = f".box\n## {fitting}\n## {fitting}y\n.end"
    assert outlined(text, *arguments) == (
        f"2:   {fitting}\n3:   {fitting[:-3]}...\n"
    )


@pytest.mark.parametrize("text", [
    "# a\n.foo", "# a\n.toc 4", "# {no}", ".set 2nd x", "# a\n.end",
    ".box\n# a", ".next", ".columns 2\n.next\n.next",
    ".columns 4\n.end", ".box\n.box\n.box\n.box\n.end",
    ".table\na|b|c|d|e|f|g|h\n.end", ".box\n.box\n    - a\n.end\n.end",
    "a[^x]\n# b", ".note x a\n.note x b",
])
def test_refuses_what_render_refuses(text):
    expected = run(text, "render", "--width", "20")
    result = run(text, "outline", "--width", "20")
    assert expected.returncode == result.returncode == 1
    assert result.stdout == expected.stdout


def test_refusal_depends_on_the_width():
    text = ".columns 4\n# a\n.end"
    result = run(text, "outline", "--width", "20")
    assert result.returncode == 1
    assert result.stdout == "line 1: too narrow\n"
    assert outlined(text) == "2: a\n"


@pytest.mark.parametrize("arguments, message", [
    (("--page", "20"), "unknown option: --page"),
    (("--width", "19"), "bad value: --width: 19"),
    (("--width",), "missing value: --width"),
])
def test_wrong_arguments(arguments, message):
    assert_error(("outline", *arguments), f"error: {message}")
