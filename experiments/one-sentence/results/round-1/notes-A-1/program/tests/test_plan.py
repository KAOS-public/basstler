import pytest
from test_optional import output, run

TEXT = (
    "+ egg: 1\n+ salt\n"
    "# Soup\nserves: 2\n- water: 1 l\n- Egg: 1\n- salt\n- chive ?\n"
    "# Apple \t cake\nserves: 12\n- egg: 3\n- @Dough: 2\n"
    "# Dough\nserves: 4\n- flour: 1 kg\n- WATER: 100 ml\n"
    "# Bread\n- yeast\n"
)


def test_example():
    assert output(TEXT, "plan", "Soup=4", "Apple cake=12") == [
        "Egg: 4",
        "flour: 500 g",
        "water: 2.05 l",
    ]


def test_one_recipe_names_are_tidied_and_compared_without_case():
    assert output(TEXT, "plan", " apple   CAKE =24") == [
        "egg: 5",
        "flour: 1 kg",
        "WATER: 100 ml",
    ]


def test_servings_of_a_recipe_named_twice_are_added():
    twice = output(TEXT, "plan", "Soup=1", "soup=3")
    assert twice == output(TEXT, "plan", "Soup=4") == ["Egg: 1", "water: 2 l"]


def test_spelled_as_first_in_the_text_whatever_the_order_of_arguments():
    printed = output(TEXT, "plan", "Dough=4", "Soup=2")
    assert printed == ["flour: 1 kg", "water: 1.1 l"]


def test_amounts_are_exact():
    text = "# A\nserves: 3\n- milk: 1\n"
    assert output(text, "plan", "A=1", "A=" + "3" + "0" * 30) == [
        "milk: 1" + "0" * 30 + ".33"
    ]


def test_the_last_equals_sign_separates():
    text = "# a=b\nserves: 1\n- egg: 1"
    assert output(text, "plan", "a=b=2") == ["egg: 2"]


def test_nothing_to_buy():
    assert output("+ a\n# A\nserves: 1\n- a: 2", "plan", "A=5") == ["nothing"]


@pytest.mark.parametrize(
    "arguments, message",
    [
        ([], "missing argument"),
        (["Soup"], "bad argument"),
        ([""], "bad argument"),
        (["=4"], "bad argument"),
        ([" \t =4"], "bad argument"),
        (["=x"], "bad argument"),
        (["Soup=4", "Soup"], "bad argument"),
        (["Soup="], "bad servings"),
        (["Soup=0"], "bad servings"),
        (["Soup=04"], "bad servings"),
        (["Soup= 4"], "bad servings"),
        (["Soup=4 "], "bad servings"),
        (["Soup=1.5"], "bad servings"),
        (["Soup=x", "Soup"], "bad servings"),
        (["Tea=1", "Soup=-1"], "bad servings"),
    ],
)
def test_wrong_call(arguments, message):
    # A wrong call goes before a wrong text.
    assert run("water", "plan", *arguments) == (2, "", f"usage: {message}\n")


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["  Green \t tea =1"], "no recipe Green tea"),
        (["bread=1"], "no serves in Bread"),
        (["Soup=1", "Bread=1", "Tea=1"], "no serves in Bread"),
        (["Tea=1", "Bread=1"], "no recipe Tea"),
    ],
)
def test_first_faulty_argument(arguments, message):
    assert run(TEXT, "plan", *arguments) == (3, f"cannot: {message}\n", "")


def test_wrong_text():
    assert run("water\nwine", "plan", "A=1") == (1, "line 1: unknown line\n", "")


def test_only_leaves_the_other_recipes_out():
    printed = output(TEXT, "plan", "Apple cake=12", "--only", "apple cake")
    assert printed == ["egg: 2", "flour: 500 g", "WATER: 50 ml"]
    expected = (3, "cannot: no recipe Soup\n", "")
    assert run(TEXT, "plan", "Soup=1", "--only", "Dough") == expected
