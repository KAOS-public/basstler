import pytest

from errors import RecipeError
from json_text import recipes_json
from recipes import parse
from test_main import assert_prints, run

TEXT = (
    "# Soup\ntags: quick,  For \t Guests \n- water\n"
    "# Bread\n"
    "# Stew\ntags: for guests\n"
    "# Tea\ntags:QUICK\n"
)


def assert_answers(arguments, output, exit_code=0, text=TEXT):
    result = run(text, *arguments)
    assert result.stdout.decode("utf-8") == output
    assert result.returncode == exit_code


def test_show_prints_the_tags_in_line_order():
    text = "# Soup\ntags:\tzesty ,  for\t\tGuests,a: b\nserves: 2"
    assert_prints(
        text, "show", "# Soup\ntags: zesty, for Guests, a: b\nserves: 2\n"
    )


def test_scale_keeps_the_tags():
    assert_answers(
        ["scale", "4"],
        "# A\nserves: 4\ntags: x, y\n",
        text="# A\nserves: 2\ntags: x,y",
    )


@pytest.mark.parametrize(
    "value",
    ["", " \t", ",", "quick,,cheap", "quick,", ",quick", "a, \t,b",
     "a,a", "for guests, FOR  \t Guests"],
)
def test_bad_tags(value):
    with pytest.raises(RecipeError) as error:
        parse(f"# A\ntags:{value}")
    assert str(error.value) == "line 2: bad value"


def test_json_has_the_tags_between_time_and_ingredients():
    text = '# A\ntags: quick, for "guests"\ntime: 5 min\n# B'
    assert recipes_json(parse(text)) == (
        '[{"title":"A","time":5,"tags":["quick","for \\"guests\\""],'
        '"ingredients":[],"steps":[]},'
        '{"title":"B","ingredients":[],"steps":[]}]'
    )


def test_tags_counts_recipes_sorted_with_the_first_spelling():
    assert_answers(["tags"], "For Guests: 2\nquick: 2\n")


def test_tags_of_one_recipe():
    assert_answers(["tags", "--only", "tea"], "QUICK: 1\n")


@pytest.mark.parametrize("text", ["", "# A\n- salt"])
def test_no_tags(text):
    assert_answers(["tags"], "nothing\n", text=text)


@pytest.mark.parametrize(
    "tag, output",
    [
        ("quick", "Soup\nTea\n"),
        (" FOR   guests ", "Soup\nStew\n"),
        ("for", "nothing\n"),
        ("quick, for guests", "nothing\n"),
        ("", "nothing\n"),
        (" \t", "nothing\n"),
    ],
)
def test_tagged(tag, output):
    assert_answers(["tagged", tag], output)


def test_tagged_one_recipe():
    assert_answers(["--only", "Stew", "tagged", "quick"], "nothing\n")


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["tagged"], "usage: missing argument\n"),
        (["tagged", "a", "b"], "usage: too many arguments\n"),
        (["tags", "a"], "usage: too many arguments\n"),
    ],
)
def test_wrong_calls(arguments, message):
    assert_answers(arguments, message, exit_code=2)


@pytest.mark.parametrize("arguments", [["tags"], ["tagged", "x"]])
def test_wrong_text(arguments):
    assert_answers(arguments, "line 1: unknown line\n", 1, text="bad")
