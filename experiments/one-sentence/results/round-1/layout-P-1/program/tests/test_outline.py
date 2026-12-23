import pytest
from test_main import run

from errors import TextError
from helpers import error_of
from outline import outline


def test_outline_is_printed_as_in_the_requirement():
    result = run("outline", text="Hello.\n# Start\n## First steps\n")
    assert (result.returncode, result.stdout, result.stderr) == (
        0, "2: Start\n3:   First steps\n", ""
    )


@pytest.mark.parametrize("text", ["", "text\n- item\n.rule\n.toc\n#no"])
def test_text_without_headings_prints_nothing(text):
    assert outline(text) == ""


def test_every_level_is_indented_by_two_more_spaces():
    assert outline("### C\n\n\n#  A \t b\n## B") == (
        "1:     C\n4: A b\n5:   B\n"
    )


def test_headings_are_found_wherever_they_stand():
    text = (".box\n# A\n.quote\n## B\n.end\n.end\n"
            ".columns 2\n# C\n.next\n# D\n.end\n.toc\n# E")
    assert outline(text) == "2: A\n4:   B\n8: C\n10: D\n13: E\n"


def test_lines_of_verbatim_text_and_tables_are_counted_but_not_read():
    text = ".verbatim\n# no\n.end\n.table\n# no\n\n.end\n# Yes"
    assert outline(text) == "8: Yes\n"


def test_title_is_as_in_the_table_of_contents():
    text = (".set who Ann\n.numbering on\n# {who} {{x}\n## Next[^a]\n"
            ".numbering off\n# Last\n.note a Text")
    assert outline(text) == "3: 1 Ann {x}\n4:   1.1 Next[^a]\n6: Last\n"


@pytest.mark.parametrize("length, title", [
    (17, "a" * 17),
    (18, "a" * 14 + "..."),
])
def test_whole_line_is_shortened_to_the_width(length, title):
    text = ".box\n# " + "a" * length + "\n.end"
    assert outline(text, 20) == f"2: {title}\n"


def test_default_width_is_sixty():
    assert outline("# " + "a" * 60) == "1: " + "a" * 54 + "...\n"


def test_width_option_sets_the_width():
    result = run("outline", "--width", "20", text="# " + "a" * 30)
    assert result.stdout == "1: " + "a" * 14 + "...\n"


@pytest.mark.parametrize("arguments, message", [
    (("--page", "20"), "error: unknown option: --page"),
    (("--width", "19"), "error: bad value: --width: 19"),
    (("--width",), "error: missing value: --width"),
    (("--width", "20", "--width", "20"),
     "error: option given twice: --width"),
])
def test_width_is_the_only_option(arguments, message):
    result = run("outline", *arguments, text="# A")
    assert (result.returncode, result.stdout) == (2, message + "\n")


@pytest.mark.parametrize("text", [
    "# A\n.foo",
    "# A\n.box",
    "# A\n.end",
    "# A\ntext[^x]",
    "# {x}",
    ".columns 2\n# A\n.next\n.next\n.end",
    ".table\na|b|c|d|e|f|g|h\n.end",
    ".box\n.box\n.box\n- item\n.end\n.end\n.end",
])
def test_text_is_refused_as_by_render(text):
    message = error_of(text, 20)
    with pytest.raises(TextError) as raised:
        outline(text, 20)
    assert str(raised.value) == message


def test_refused_text_prints_only_its_error():
    result = run("outline", "--width", "20", text="# A\n.columns 4\n.end")
    assert (result.returncode, result.stdout, result.stderr) == (
        1, "line 2: too narrow\n", ""
    )
