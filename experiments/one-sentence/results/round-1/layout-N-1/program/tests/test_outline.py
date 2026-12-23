import pytest

from errors import TextError
from outline import outline
from test_main import run


def outlined(text, width=40):
    return outline(text, width=width).splitlines()


def test_command_prints_line_numbers_and_indented_titles():
    result = run("outline", text="Hello.\n# Start\n## First steps\n")
    assert (result.returncode, result.stdout) == (
        0, "2: Start\n3:   First steps\n")


@pytest.mark.parametrize("text", ["", "some text\n- item\n.rule\n"])
def test_text_without_headings_prints_nothing(text):
    assert outline(text) == ""


def test_lists_headings_inside_all_blocks_in_input_order():
    text = (".box\n# A\n.end\n.quote\n### B\n.end\n"
            ".columns 2\n## C\n.next\n# D\n.end\n")
    assert outlined(text) == ["2: A", "5:     B", "8:   C", "10: D"]


def test_lines_of_verbatim_and_table_blocks_are_counted_but_no_headings():
    text = ".verbatim\n# no\n.end\n.table\n# no\n\n.end\n# yes\n"
    assert outlined(text) == ["8: yes"]


def test_title_has_values_and_numbers_but_keeps_note_references():
    text = ".set x Tea\n.numbering on\n#  {x}   [^a]\n.note a b\n"
    assert outlined(text) == ["3: 1 Tea [^a]"]


def test_narrow_block_does_not_shorten_the_title():
    text = ".box\n# abcdefghijklmnop\n.end\n"
    assert outlined(text, width=20) == ["2: abcdefghijklmnop"]


def test_whole_line_is_shortened_to_the_width():
    text = "## " + "a" * 15 + "\n## " + "b" * 16 + "\n"
    assert outlined(text, width=20) == [
        "1:   " + "a" * 15, "2:   " + "b" * 12 + "..."]


def test_width_is_60_without_the_option():
    result = run("outline", text="# " + "a" * 70)
    assert result.stdout == "1: " + "a" * 54 + "...\n"


@pytest.mark.parametrize("text, message", [
    ("# A\n.foo\n", "line 2: unknown directive: .foo"),
    ("# A\n.box\n", "line 2: not closed: .box"),
    ("# A\n[^no]\n", "line 2: unknown note: no"),
    ("# {no}\n", "line 1: unknown value: no"),
])
def test_refuses_what_render_refuses(text, message):
    with pytest.raises(TextError) as caught:
        outline(text)
    assert str(caught.value) == message
    for command in ("outline", "render"):
        result = run(command, text=text)
        assert (result.returncode, result.stdout) == (1, f"{message}\n")


def test_errors_depend_on_the_width():
    text = ".box\n.box\n.box\n# A\n.end\n.end\n.end\n"
    assert run("outline", "--width", "20", text=text).stdout == "4: A\n"
    deeper = f".box\n{text}.end\n"
    result = run("outline", "--width", "20", text=deeper)
    assert (result.returncode, result.stdout) == (1, "line 4: too narrow\n")


def test_page_is_no_option_of_outline():
    result = run("outline", "--page", "10")
    assert (result.returncode, result.stdout) == (
        2, "error: unknown option: --page\n")
