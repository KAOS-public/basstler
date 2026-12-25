"""Lines at home: what buy takes away and what stock prints."""
import pytest

from test_all_errors import check_lines
from test_main import call, run
from test_optional import printed


def check_output(arguments, text, *lines):
    assert call(arguments, text.encode()) == printed(*lines)


def buy(text, *lines):
    check_output(["buy"], text, *lines)


def test_at_home_without_amount_is_not_bought_at_all():
    text = "+ Salt\n+ salt: 1 g\n# A\n- salt: 5 kg\n- salt: 2\n- SALT\n- egg"
    buy(text, "egg")


@pytest.mark.parametrize(
    "home, need, left",
    [
        ("flour: 1 kg", "flour: 1500 g", "flour: 500 g"),
        ("flour: 200 g", "flour: 1.5 kg", "flour: 1.3 kg"),
        ("milk: 1 l", "milk: 2500 ml", "milk: 1.5 l"),
        ("egg: 1", "egg: 3", "egg: 2"),
        ("egg: 1", "egg: 3 box", "egg: 3 box"),
        ("egg: 1 box", "egg: 3", "egg: 3"),
        ("egg: 1/3", "egg: 1/2", "egg: 0.17"),
        ("egg: 1", "egg: 1.001", "egg: 0.01"),
        ("egg: 3", "egg: 3", "nothing"),
        ("egg: 4", "egg: 3", "nothing"),
        ("salt: 1 g", "salt", "nothing"),
        ("salt", "salt", "nothing"),
        ("pepper: 1", "salt", "salt"),
    ],
)
def test_amounts_at_home_are_taken_away(home, need, left):
    buy(f"+ {home}\n# A\n- {need}", left)


def test_lines_at_home_add_up_before_they_are_taken_away():
    buy("+ flour: 1 kg\n+ Flour: 500 g\n# A\n- flour: 2 kg", "flour: 500 g")


def test_need_without_amount_beside_a_covered_one():
    buy("+ salt: 5 g\n# A\n- salt\n- salt: 2 g", "nothing")
    buy("+ salt: 1 g\n# A\n- salt\n- salt: 2 g", "salt: 1 g")
    buy("+ salt: 1 g\n# A\n- salt\n- salt: 2 spoon", "salt: 2 spoon")


def test_home_never_decides_the_spelling():
    buy("+ FLOUR: 1 g\n# A\n- Flour: 3 g", "Flour: 2 g")


def test_optional_and_nested_ingredients():
    text = "+ egg: 1\n# A\n- @B: 4\n- egg: 1 ?\n# B\nserves: 2\n- egg: 1"
    # B is needed twice for A and counts once on its own: 3 eggs, one at home.
    buy(text, "egg: 2")
    check_output(["buy", "--all"], text, "egg: 3")


def test_stock_adds_up_and_sorts():
    text = (
        "+ Salt: 2 g\n+ flour: 1500 g\n+ salt\n+ SALT: 1\n"
        "+ milk: 0.5 l\n+ Flour: 1 cup\n+ flour: 1 kg\n# A\n- egg"
    )
    lines = ["flour: 1 cup", "flour: 2.5 kg", "milk: 500 ml", "Salt"]
    check_output(["stock"], text, *lines)
    check_output(["stock", "--only", "a"], text, *lines)


def test_marks_have_no_meaning_at_home():
    text = "+ pepper ?\n+ @Dough: 2\n+ ?\n# A\n- pepper"
    check_output(["stock"], text, "?", "@Dough: 2", "pepper ?")
    buy(text, "pepper")


def test_stock_without_lines_at_home():
    check_output(["stock"], "# A\n- salt", "nothing")


@pytest.mark.parametrize("command", ["show", "json", "names", "titles"])
def test_other_commands_leave_the_lines_out(command):
    text = b"# A\n- egg"
    assert run(command, b"+ salt\n" + text) == run(command, text)


@pytest.mark.parametrize(
    "line, message",
    [
        ("+", "missing text"),
        ("+ : 1", "missing name"),
        ("+ egg:", "bad amount"),
        ("+ egg: 1 ?", "bad amount"),
    ],
)
def test_wrong_lines_at_home(line, message):
    check_lines(f"{line}\n# A", f"1: {message}")


@pytest.mark.parametrize(
    "line, message",
    [("+", "missing text"), ("+ : x", "too late"), ("+ salt", "too late")],
)
@pytest.mark.parametrize("title", ["# A", "#"])
def test_lines_after_a_title(title, line, message):
    first = ["1: missing text"] if title == "#" else []
    # Such a line is no ingredient or step: information may still follow.
    check_lines(f"{title}\n{line}\nserves: 2", *first, f"2: {message}")


def test_stock_call_and_errors():
    assert call(["stock", "x"], b"x") == (b"usage: too many arguments\n", 2)
    assert call(["stock"], b"+") == (b"line 1: missing text\n", 1)
    result = call(["stock", "--only", "B"], b"+ salt\n# A")
    assert result == (b"cannot: no recipe B\n", 3)
