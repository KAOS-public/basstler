import pytest
from test_optional import output, run


def lines(*written):
    return "".join(f"{line}\n" for line in written)


def needing(at_home, needed):
    return lines(*(f"+ {each}" for each in at_home), "# A") + lines(
        *(f"- {each}" for each in needed)
    )


@pytest.mark.parametrize(
    "at_home, needed, bought",
    [
        (["flour"], ["flour: 1 kg", "flour: 2 cup", "flour"], ["nothing"]),
        (["a: 1", "a"], ["a: 5"], ["nothing"]),
        (["flour: 1 kg"], ["flour: 1500 g"], ["flour: 500 g"]),
        (["flour: 200 g", "flour: 0.3 kg"], ["flour: 2 kg"], ["flour: 1.5 kg"]),
        (["milk: 1 ml"], ["milk: 1 l"], ["milk: 999 ml"]),
        (["egg: 2"], ["egg: 1", "egg: 1"], ["nothing"]),
        (["egg: 9"], ["egg: 1"], ["nothing"]),
        (["a: 1/3"], ["a: 2/3", "a: 1/3"], ["a: 0.67"]),
        (["a: 1"], ["a: 1.001"], ["a: 0.01"]),
        (["flour: 1 kg"], ["flour: 1 cup", "flour: 3"], ["flour: 3", "flour: 1 cup"]),
        (["salt: 1 g"], ["salt"], ["nothing"]),
        (["salt: 1 g"], ["salt: 1 g", "salt"], ["nothing"]),
        (["salt: 1"], ["salt: 2 g", "salt"], ["salt: 2 g"]),
        (["OLIVE  oil: 1 l"], ["Olive Oil: 2 l"], ["Olive Oil: 1 l"]),
        (["pepper"], ["salt"], ["salt"]),
        (["salt?"], ["salt"], ["salt"]),
        (["salt?"], ["salt??"], ["nothing"]),
    ],
)
def test_buy(at_home, needed, bought):
    assert output(needing(at_home, needed), "buy") == bought


def test_buy_all_takes_away_what_is_at_home():
    text = needing(["egg: 1", "salt"], ["Egg: 3 ?", "salt?", "oil?"])
    assert output(text, "buy", "--all") == ["Egg: 2", "oil"]


def test_buy_takes_away_from_sub_recipes():
    text = "+ egg: 1\n# A\n- @B: 2\n# B\nserves: 1\n- egg: 2\n"
    assert output(text, "buy", "--only", "a") == ["egg: 3"]


@pytest.mark.parametrize(
    "at_home, stocked",
    [
        ([], ["nothing"]),
        (["flour: 1 kg", "salt"], ["flour: 1 kg", "salt"]),
        (["a: 600 g", "A: 600 g", "a: 1"], ["a: 1", "a: 1.2 kg"]),
        (["Salt: 1", "salt", "SALT: 2 g", "salt"], ["Salt"]),
        (["b?", "@c: 2 g", "a: 1 l"], ["@c: 2 g", "a: 1 l", "b?"]),
    ],
)
def test_stock(at_home, stocked):
    assert output(needing(at_home, ["x: 1"]), "stock") == stocked


def test_stock_with_only():
    assert output("+ salt\n# A\n# B", "stock", "--only", "b") == ["salt"]
    assert run("+ salt\n", "stock", "--only", "b") == (3, "cannot: no recipe b\n", "")


@pytest.mark.parametrize(
    "command, printed",
    [
        ("show", ["# A", "- salt"]),
        ("names", ["salt"]),
        ("json", ['[{"title":"A","ingredients":[{"name":"salt"}],"steps":[]}]']),
    ],
)
def test_other_commands_leave_it_out(command, printed):
    assert output("+ Salt: 1\n# A\n- salt\n", command) == printed


@pytest.mark.parametrize(
    "text, message",
    [
        ("+", "line 1: missing text"),
        ("# A\n+", "line 2: missing text"),
        ("# A\n+ : x", "line 2: too late"),
        ("#\n+ a", "line 2: too late"),
        ("+ : x", "line 1: missing name"),
        ("+ a:", "line 1: bad amount"),
        ("+ a: 1 ?", "line 1: bad amount"),
        ("+ @a: x", "line 1: bad amount"),
    ],
)
def test_wrong_line(text, message):
    printed = run(text, "check")[1].splitlines()
    assert message in printed


def test_too_late_line_does_not_end_the_information():
    text = "# A\n+ salt\nserves: 2"
    assert run(text, "check") == (1, "line 2: too late\n", "")
