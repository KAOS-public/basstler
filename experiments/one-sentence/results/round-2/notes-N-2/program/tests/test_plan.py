"""plan: a shopping list for chosen recipes and servings."""
import pytest

from test_main import call
from test_optional import printed

WEEK = (
    b"+ flour: 100 g\n"
    b"# Soup\nserves: 2\n- water: 1 l\n- Salt\n- parsley ?\n"
    b"# Apple  Cake\nserves: 12\n- @Dough: 2\n- apple: 6\n- @Cream: 1 ?\n"
    b"# Dough\nserves: 4\n- flour: 1 kg\n"
    b"# Cream\nserves: 1\n- cream: 1 l\n"
    b"# Bread\n- FLOUR: 5 kg\n"
    b"# a=b\nserves: 1\n- egg: 1\n"
)


def plan(*arguments):
    return call(["plan", *arguments], WEEK)


def test_amounts_follow_the_servings():
    result = plan("Soup=4", "apple   cake=6")
    # Half a cake needs 1 serving of dough: 250 g of flour, 100 g are at home.
    assert result == printed("apple: 3", "flour: 150 g", "Salt", "water: 2 l")


def test_servings_of_one_recipe_add_up_and_home_counts_once():
    assert plan("Dough=1", "dough=3") == printed("flour: 900 g")


def test_a_named_recipe_that_another_named_one_contains():
    result = plan("Dough=4", "Apple cake=12")
    assert result == printed("apple: 6", "flour: 1.4 kg")


def test_spelling_is_that_of_the_first_place_in_the_text():
    text = b"# A\nserves: 1\n- Egg\n# B\nserves: 1\n- EGG"
    assert call(["plan", "B=1", "A=1"], text) == printed("Egg")


def test_the_last_separator_counts():
    assert plan("a=b=3") == printed("egg: 3")


def test_nothing_to_buy():
    assert call(["plan", "A=1"], b"# A\nserves: 1") == printed("nothing")


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "missing argument"),
        (["Soup"], "bad argument"),
        (["--all"], "bad argument"),
        (["=2"], "bad argument"),
        ([" \t=x"], "bad argument"),
        (["Soup="], "bad servings"),
        (["Soup=0"], "bad servings"),
        (["Soup=02"], "bad servings"),
        (["Soup= 2"], "bad servings"),
        (["Soup=2 "], "bad servings"),
        (["Soup=1.5"], "bad servings"),
        (["Soup=1", "Soup=x", "Soup"], "bad servings"),
        (["Nope=1", "Soup"], "bad argument"),
    ],
)
def test_wrong_calls(arguments, message):
    expected = (f"usage: {message}\n".encode(), 2)
    assert call(["plan", *arguments], b"x") == expected


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["Soup=1", " No  Pie =1", "bread=1"], "no recipe No Pie"),
        (["bread=1", "No Pie=1"], "no serves in Bread"),
    ],
)
def test_first_faulty_argument(arguments, message):
    assert plan(*arguments) == (f"cannot: {message}\n".encode(), 3)


def test_only():
    others = ["Nope=1", "Bread=1", "Soup=2"]
    assert plan(*others, "--only", "soup") == printed("Salt", "water: 1 l")
    assert plan("Dough=4", "--only", "Apple cake") == printed("nothing")
    assert plan("Bread=1", "--only", "Bread") == (b"cannot: no serves in Bread\n", 3)
    assert plan("Bread=1", "--only", "Pie") == (b"cannot: no recipe Pie\n", 3)


def test_wrong_text():
    assert call(["plan", "A=1"], b"x") == (b"line 1: unknown line\n", 1)
