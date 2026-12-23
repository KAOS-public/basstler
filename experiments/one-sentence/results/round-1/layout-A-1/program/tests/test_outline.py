import pytest

from test_render import run


def outline(text, *options):
    result = run(text, "outline", *options)
    assert result.returncode == 0
    return result.stdout.decode("ascii").replace("\r\n", "\n")


def test_example():
    text = "Hello.\n# Start\n## First steps"
    assert outline(text) == "2: Start\n3:   First steps\n"


@pytest.mark.parametrize("text", ["", "Hello.\n- item\n#\n#### four"])
def test_text_without_headings_prints_nothing(text):
    assert outline(text) == ""


def test_headings_inside_blocks_in_input_order():
    text = (
        ".box\n# a\n.end\n.columns 2\n## b\n.quote\n### c\n.end\n"
        ".next\n# d\n.end"
    )
    assert outline(text) == "2: a\n5:   b\n7:     c\n10: d\n"


@pytest.mark.parametrize("block", [".verbatim", ".table"])
def test_lines_taken_as_text_are_no_headings(block):
    assert outline(f"{block}\n# a\n.end") == ""


def test_line_numbers_count_every_line_of_the_input():
    text = "\r\n.set a x\r\n.toc\r\n\r\n# {a}\r\n"
    assert outline(text) == "5: x\n"


def test_title_is_numbered_and_its_blanks_joined():
    text = ".numbering on\n#  a \t b\n## c"
    assert outline(text) == "2: 1 a b\n3:   1.1 c\n"


def test_full_width_even_inside_a_narrow_block():
    title = "a title longer than a column"
    text = f".columns 2\n# {title}\n.end"
    assert outline(text, "--width", "40") == f"2: {title}\n"


@pytest.mark.parametrize("length, printed", [
    (15, "a" * 15),
    (16, "a" * 12 + "..."),
])
def test_number_and_indent_count_for_the_width(length, printed):
    text = f"## {'a' * length}"
    assert outline(text, "--width", "20") == f"1:   {printed}\n"


def test_default_width_is_that_of_render():
    assert outline("# " + "a" * 60) == "1: " + "a" * 54 + "...\n"


@pytest.mark.parametrize("text", [
    "# a\n.foo",
    "# a\n.box",
    "# a\n.end",
    "# a\n{x}",
    "# a\nsee[^x]",
    ".box\n" * 4 + "text\n" + ".end\n" * 4,
    ".table\na|b|c|d|e|f|g|h\n.end",
])
def test_text_is_refused_as_by_render(text):
    options = ("--width", "20")
    refused = run(text, "render", *options)
    result = run(text, "outline", *options)
    assert refused.returncode == 1
    assert (result.returncode, result.stdout) == (1, refused.stdout)


@pytest.mark.parametrize("options, message", [
    (["--page", "20"], "unknown option: --page"),
    (["--width", "19"], "bad value: --width: 19"),
    (["--width"], "missing value: --width"),
])
def test_width_is_the_only_option(options, message):
    result = run("# a", "outline", *options)
    assert result.returncode == 2
    assert result.stdout.decode().splitlines() == [f"error: {message}"]
