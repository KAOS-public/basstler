import pytest

from test_render import rendered, run


def test_example():
    text = "- one\ngoes on\n  - two\n"
    assert rendered(text) == "- one goes on\n  - two\n"


@pytest.mark.parametrize("line, printed", [
    ("- a", "- a"),
    ("  - a", "  - a"),
    ("    - a", "    - a"),
    ("-\ta \t b  ", "- a b"),
    ("-    a", "- a"),
    ("- - a", "- - a"),
    ("- # a", "- # a"),
    ("- .foo", "- .foo"),
])
def test_item(line, printed):
    assert rendered(line) == printed + "\n"


@pytest.mark.parametrize("line", [
    "-", "- ", "-\t ", "-a", " - a", "   - a", "     - a", "      - a",
    "\t- a", " \t- a", "* a", "a - b",
])
def test_other_lines_are_text(line):
    text = " ".join(line.split())
    assert rendered(f"x\n{line}\ny") == f"x {text} y\n"


@pytest.mark.parametrize("line", ["more", "  more", "\tmore", "-more"])
def test_text_below_item_belongs_to_it(line):
    assert rendered(f"- a\n{line}") == f"- a {line.strip()}\n"


def test_levels_follow_in_any_order():
    text = "    - c\n- a\n    - c\n  - b\n- a"
    assert rendered(text) == "    - c\n- a\n    - c\n  - b\n- a\n"


def test_item_ends_paragraph_and_list_is_its_own_part():
    assert rendered("p\n- a\n- b") == "p\n\n- a\n- b\n"


@pytest.mark.parametrize("between, printed", [
    ("", ""),
    (" \t", ""),
    ("### h", "h\n\n"),
    (".rule", "-" * 60 + "\n\n"),
])
def test_list_is_ended(between, printed):
    text = f"- a\n{between}\n- b"
    assert rendered(text) == f"- a\n\n{printed}- b\n"


def test_text_after_blank_line_is_a_paragraph():
    assert rendered("- a\n\nb") == "- a\n\nb\n"


@pytest.mark.parametrize("indentation", ["", "  ", "    "])
def test_item_is_filled_into_the_room_left(indentation):
    marker = indentation + "- "
    room = 20 - len(marker)
    first, second = "a" * 5, "b" * (room - 6)
    text = f"{indentation}- {first} {second}\n{first}\n{second}b"
    result = run(text, "render", "--width", "20")
    under = " " * len(marker)
    assert result.stdout == (
        f"{marker}{first} {second}\n{under}{first}\n{under}{second}b\n"
    )


def test_long_word_in_item_is_cut():
    result = run(f"  - a {'x' * 20} b", "render", "--width", "20")
    assert result.stdout == f"  - a\n    {'x' * 15}-\n    xxxxx b\n"


def test_long_first_word_starts_beside_the_marker():
    result = run(f"- {'x' * 20}", "render", "--width", "20")
    assert result.stdout == f"- {'x' * 17}-\n  xxx\n"


def test_error_below_list_prints_only_the_error():
    result = run("- a\nb\n.foo", "render")
    assert result.returncode == 1
    assert result.stdout == "line 3: unknown directive: .foo\n"
