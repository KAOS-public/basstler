"""The command plan: a shopping list for chosen recipes and servings."""

import pytest
from test_main import run
from test_references import output

TEXT = (
    "+ flour: 100 g\n"
    "# Soup\nserves: 2\n- water: 1 l\n- salt\n- pepper: 1?\n"
    "# Apple  cake\nserves: 8\n- @Dough: 2\n- apple: 4\n"
    "# Dough\nserves: 4\n- flour: 1 kg\n- egg: 1\n"
    "# Tea\n- water: 1 cup\n"
    "# a=b\nserves: 1\n- x: 1\n"
)


@pytest.mark.parametrize(
    "arguments, lines",
    [
        (("Soup=4",), "salt\nwater: 2 l\n"),
        (("Soup=1",), "salt\nwater: 500 ml\n"),
        (("Apple cake=12",), "apple: 6\negg: 0.75\nflour: 650 g\n"),
        ((" apple \t CAKE =8",), "apple: 4\negg: 0.5\nflour: 400 g\n"),
        (("Soup=1", "soup=3"), "salt\nwater: 2 l\n"),
        # A named recipe inside another named one counts for both.
        (("Dough=4", "Apple cake=8"), "apple: 4\negg: 1.5\nflour: 1.4 kg\n"),
        (("Apple cake=8", "Dough=4"), "apple: 4\negg: 1.5\nflour: 1.4 kg\n"),
        (("a=b=3",), "x: 3\n"),
    ],
)
def test_plan(arguments, lines):
    assert output("plan", *arguments, text=TEXT) == (lines, 0)


def test_what_is_at_home_is_taken_away_once():
    text = "+ x: 1\n# A\nserves: 1\n- x: 1\n# B\nserves: 1\n- x: 1\n"
    assert output("plan", "A=1", "B=1", text=text) == ("x: 1\n", 0)


def test_spelling_and_order_are_those_of_the_text():
    text = "# A\nserves: 1\n- Egg: 1\n# B\nserves: 1\n- EGG: 1\n"
    assert output("plan", "B=1", "A=1", text=text) == ("Egg: 2\n", 0)


def test_nothing_to_buy():
    assert output("plan", "A=1", text="+ x\n# A\nserves: 1\n- x: 1\n") == (
        "nothing\n",
        0,
    )


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("Cake=1",), "cannot: no recipe Cake\n"),
        ((" green \t CAKE =1",), "cannot: no recipe green CAKE\n"),
        (("tEA=1",), "cannot: no serves in Tea\n"),
        (("Soup=1", "Tea=1", "Cake=1"), "cannot: no serves in Tea\n"),
        (("Cake=1", "Tea=1"), "cannot: no recipe Cake\n"),
    ],
)
def test_cannot(arguments, message):
    assert output("plan", *arguments, text=TEXT) == (message, 3)


@pytest.mark.parametrize(
    "arguments, lines, code",
    [
        (("Soup=2", "Dough=4", "--only", "soup"), "salt\nwater: 1 l\n", 0),
        (("Soup=2", "--only", "Dough"), "nothing\n", 0),
        (("Soup=2", "--only", "Egg"), "cannot: no recipe Egg\n", 3),
        (("Tea=2", "--only", "Soup"), "cannot: no serves in Tea\n", 3),
    ],
)
def test_only(arguments, lines, code):
    assert output("plan", *arguments, text=TEXT) == (lines, code)


def test_wrong_text_is_reported_first():
    assert output("plan", "A=1", text="water\n") == ("line 1: unknown line\n", 1)


@pytest.mark.parametrize(
    "arguments, message",
    [
        ((), "missing argument"),
        (("Soup",), "bad argument"),
        (("",), "bad argument"),
        (("=2",), "bad argument"),
        ((" \t =2",), "bad argument"),
        (("=",), "bad argument"),
        *(
            ((f"Soup={servings}",), "bad servings")
            for servings in ["", "0", "04", " 4", "4 ", "+4", "-1", "1.5", "x"]
        ),
        (("Soup=1", "Tea", "A=0"), "bad argument"),
        (("Soup=1", "A=0", "Tea"), "bad servings"),
    ],
)
def test_wrong_call(arguments, message):
    result = run("plan", *arguments, text=b"water\n")
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == f"usage: {message}\n".encode()
