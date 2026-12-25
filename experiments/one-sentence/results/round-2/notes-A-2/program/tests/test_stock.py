"""What is at home: the lines with "+", the command stock and what buy leaves."""

import pytest
from test_main import assert_output


def test_stock_with_only():
    text = "+ salt\n# A\n"
    assert_output("stock --only a", text, "salt\n")
    assert_output("stock --only B", text, "cannot: no recipe B\n", 3)


@pytest.mark.parametrize(
    "home_line, message",
    [
        ("+", "missing text"),
        ("+ \t", "missing text"),
        ("+ :", "missing name"),
        ("+ : x", "missing name"),
        ("+ egg:", "bad amount"),
        ("+ egg: 0", "bad amount"),
        ("+ egg: 1 ?", "bad amount"),
        ("+ egg: 1?", "bad amount"),
    ],
)
def test_wrong_home_line(home_line, message):
    assert_output("check", f"{home_line}\n# A\n", f"line 1: {message}\n", 1)


@pytest.mark.parametrize(
    "line, message",
    [("+", "missing text"), ("+ salt", "too late"), ("+ : x", "too late")],
)
@pytest.mark.parametrize("title", ["# A", "#"])
def test_home_line_after_a_title(title, line, message):
    first = "line 1: missing text\n" if title == "#" else ""
    assert_output("check", f"{title}\n{line}\n", f"{first}line 2: {message}\n", 1)


def test_late_home_line_leaves_information_in_time():
    assert_output("check", "# A\n+ salt\nserves: 2\n", "line 2: too late\n", 1)


@pytest.mark.parametrize("command", ["show", "json"])
def test_home_lines_are_not_printed(command):
    output = {
        "show": "# A\n- salt\n",
        "json": '[{"title":"A","ingredients":[{"name":"salt"}],"steps":[]}]\n',
    }
    assert_output(command, "+ flour: 1 kg\n# A\n- salt\n", output[command])


def test_names_ignores_what_is_at_home():
    assert_output("names", "+ SALT\n+ oil\n# A\n- salt\n", "salt\n")


@pytest.mark.parametrize(
    "home, needed, bought",
    [
        (["flour"], ["flour: 1 kg", "flour: 2 cup", "flour"], "nothing\n"),
        (["flour", "flour: 1 g"], ["flour: 1 kg"], "nothing\n"),
        (["FLOUR: 1 kg"], ["Flour: 1500 g"], "Flour: 500 g\n"),
        (["flour: 200 g"], ["flour: 1.2 kg"], "flour: 1 kg\n"),
        (["flour: 1 kg"], ["flour: 1000 g"], "nothing\n"),
        (["flour: 2 kg"], ["flour: 5 g"], "nothing\n"),
        (["milk: 1/3", "milk: 1/3"], ["milk: 1"], "milk: 0.33\n"),
        (["milk: 1 cup"], ["milk: 1 l"], "milk: 1 l\n"),
        (["milk: 1"], ["milk: 1 l"], "milk: 1 l\n"),
        (["egg: 2"], ["egg: 3", "egg: 5 g"], "egg: 1\negg: 5 g\n"),
        (["salt: 1 g"], ["salt"], "nothing\n"),
        (["salt: 9 g"], ["salt", "salt: 5 g"], "nothing\n"),
        (["salt: 1 cup"], ["salt", "salt: 5 g"], "salt: 5 g\n"),
        (["pepper?"], ["pepper"], "pepper\n"),
    ],
)
def test_buy_takes_away_what_is_at_home(home, needed, bought):
    text = "".join(f"+ {each}\n" for each in home)
    text += "# A\n" + "".join(f"- {each}\n" for each in needed)
    assert_output("buy", text, bought)


def test_buy_takes_away_from_optional_and_inner_recipes():
    text = (
        "+ egg: 3\n# A\n- @B: 2\n- egg: 1 ?\n"
        "# B\nserves: 1\n- egg: 2\n"
    )
    assert_output("buy", text, "egg: 3\n")
    assert_output("buy --all", text, "egg: 4\n")


def test_home_does_not_decide_the_spelling_of_buy():
    assert_output("buy", "+ EGG: 1\n# A\n- Egg: 2\n", "Egg: 1\n")


@pytest.mark.parametrize("text", ["", "# A\n- salt\n"])
def test_stock_without_home_lines(text):
    assert_output("stock", text, "nothing\n")


def test_stock_gathers_what_is_at_home():
    text = (
        "+ Salt: 1 g\n+ flour: 500 g\n+ @Sauce: 2\n+ flour: 1/2 kg\n+ egg: 2\n"
        "+ salt\n+ pepper?\n+ egg: 5 g\n+ SALT: 2 cup\n# A\n- oil\n"
    )
    output = "@Sauce: 2\negg: 2\negg: 5 g\nflour: 1 kg\npepper?\nSalt\n"
    assert_output("stock", text, output)
