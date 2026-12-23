import pytest

from test_optional import assert_answers


def assert_buys(text, output, *options):
    assert_answers(("buy", *options), output, text=text)


@pytest.mark.parametrize(
    "at_home, needed, output",
    [
        ("+ salt", "- salt: 2 g\n- salt: 1 cup\n- salt", "nothing\n"),
        ("+ salt: 1 g\n+ salt", "- salt: 2 kg", "nothing\n"),
        ("+ egg: 1", "- egg: 3", "egg: 2\n"),
        ("+ egg: 3", "- egg: 3", "nothing\n"),
        ("+ egg: 4", "- egg: 3", "nothing\n"),
        ("+ flour: 1 kg", "- flour: 1200 g", "flour: 200 g\n"),
        ("+ flour: 200 g", "- flour: 1.5 kg", "flour: 1.3 kg\n"),
        ("+ milk: 0.5 l\n+ milk: 500 ml", "- milk: 2.5 l", "milk: 1.5 l\n"),
        ("+ milk: 1 cup", "- milk: 1 l", "milk: 1 l\n"),
        ("+ milk: 1", "- milk: 1 cup\n- milk: 3", "milk: 2\nmilk: 1 cup\n"),
        ("+ salt: 1 cup", "- salt", "nothing\n"),
        ("+ salt: 5 g", "- salt\n- salt: 2 g", "nothing\n"),
        ("+ salt: 1 cup", "- salt\n- salt: 2 g", "salt: 2 g\n"),
        ("+ x: 1/3", "- x: 1/3\n- x: 0.001", "x: 0.01\n"),
        ("+ OLIVE  oil: 1 l", "- Olive Oil: 2 l", "Olive Oil: 1 l\n"),
        ("+ pepper?", "- pepper\n- pepper??", "pepper\n"),
        ("+ @Dough", "- @Dough: 1\n# Dough\nserves: 1\n- egg: 1", "egg: 2\n"),
    ],
)
def test_buy_takes_away_what_is_at_home(at_home, needed, output):
    assert_buys(f"{at_home}\n# A\n{needed}", output)


def test_buy_all_takes_away_from_optional_ingredients_and_references():
    text = "+ flour: 100 g\n# A\n- @B: 1 ?\n# B\nserves: 1\n- flour: 150 g"
    assert_buys(text, "flour: 50 g\n", "--only", "B")
    assert_buys(text, "flour: 50 g\n")
    assert_buys(text, "flour: 200 g\n", "--all")
    assert_buys(text, "nothing\n", "--only", "A")
    assert_buys(text, "flour: 50 g\n", "--only", "A", "--all")


def test_stock_adds_up_and_sorts():
    text = (
        "+ Sugar: 500 g\n+ salt: 2 g\n+ egg: 2 cup\n+ sugar: 0.5 kg\n+ SALT\n"
        "+ egg: 1\n+ salt: 1 cup\n+ pepper ?\n+ @x: 2\n# A\n- flour: 1 g"
    )
    output = "@x: 2\negg: 1\negg: 2 cup\npepper ?\nsalt\nSugar: 1 kg\n"
    assert_answers(("stock",), output, text=text)
    assert_answers(("stock", "--only", "A"), output, text=text)


def test_stock_without_lines_and_wrong_calls():
    assert_answers(("stock",), "nothing\n", text="# A\n- salt")
    assert_answers(("stock", "x"), "usage: too many arguments\n", 2, text="")
    assert_answers(("stock", "--only", "B"), "cannot: no recipe B\n", 3, text="+ a")


def test_other_commands_leave_out_the_lines_at_home():
    text = "+ egg\n# A\n- salt"
    assert_answers(("show",), "# A\n- salt\n", text=text)
    assert_answers(("names",), "salt\n", text=text)
    assert_answers(
        ("json",),
        '[{"title":"A","ingredients":[{"name":"salt"}],"steps":[]}]\n',
        text=text,
    )


@pytest.mark.parametrize(
    "text, output",
    [
        ("+", "line 1: missing text\n"),
        ("+ : x", "line 1: missing name\n"),
        ("+ egg:", "line 1: bad amount\n"),
        ("+ egg: ?", "line 1: bad amount\n"),
        ("+ egg: 1 ?", "line 1: bad amount\n"),
        ("+ egg: 0", "line 1: bad amount\n"),
        ("# A\n+", "line 2: missing text\n"),
        ("# A\n+ : x", "line 2: too late\n"),
        ("#\n+ egg", "line 1: missing text\nline 2: too late\n"),
        ("# A\n+ egg\nserves: 1", "line 2: too late\n"),
        ("+ egg:\nserves: 1", "line 1: bad amount\nline 2: no recipe yet\n"),
    ],
)
def test_wrong_lines(text, output):
    assert_answers(("check",), output, 1, text=text)
