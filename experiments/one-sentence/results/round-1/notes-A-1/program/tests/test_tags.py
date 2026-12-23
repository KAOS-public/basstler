import pytest
from test_main import run
from test_only import call

TEXT = (
    "# Soup\ntags: quick, for guests\n"
    "# Bread\n"
    "# Tea\ntags:  QUICK ,\tFor \t Guests,cheap\n"
    "# Cake\ntags: for guests\n"
)


def test_show_keeps_order_of_line_among_information():
    text = "# Soup\ntime: 5 min\ntags:b ,  a\t  c\nserves: 2\n- salt"
    printed = "# Soup\ntime: 5 min\ntags: b, a c\nserves: 2\n- salt\n"
    assert run("show", text) == (printed, 0)


def test_scale_keeps_tags():
    text = "# Soup\nserves: 2\ntags: quick"
    assert run("scale 4", text) == ("# Soup\nserves: 4\ntags: quick\n", 0)


def test_json_has_tags_between_time_and_ingredients():
    text = '# Soup\ntags: quick, for "guests"\ntime: 5 min'
    printed = (
        '[{"title":"Soup","time":5,"tags":["quick","for \\"guests\\""],'
        '"ingredients":[],"steps":[]}]\n'
    )
    assert run("json", text) == (printed, 0)


@pytest.mark.parametrize(
    "written",
    ["", " \t", ",", "quick,,cheap", ",quick", "quick,", "a, a", "a b,A \t B"],
)
def test_bad_value(written):
    assert run("check", f"# Soup\ntags: {written}") == ("line 2: bad value\n", 1)


@pytest.mark.parametrize(
    "lines, message",
    [("tags: a\ntags: b", "given twice"), ("- salt\ntags: b", "too late")],
)
def test_tags_line_follows_rules_of_information(lines, message):
    assert run("check", f"# Soup\n{lines}") == (f"line 3: {message}\n", 1)


def test_tags_counted_as_names_first_spelling_sorted():
    assert run("tags", TEXT) == ("cheap: 1\nfor guests: 3\nquick: 2\n", 0)


@pytest.mark.parametrize("text", ["", "# Soup"])
def test_tags_without_any(text):
    assert run("tags", text) == ("nothing\n", 0)


@pytest.mark.parametrize("tag", ["for guests", " FOR \t guests "])
def test_tagged_in_text_order(tag):
    assert call(["tagged", tag], TEXT) == ("Soup\nTea\nCake\n", "", 0)


@pytest.mark.parametrize("tag", ["", " ", "slow", "for", "quick, for guests"])
def test_tagged_with_unused_tag(tag):
    assert call(["tagged", tag], TEXT) == ("nothing\n", "", 0)


def test_one_recipe_alone():
    assert call(["tags", "--only", "soup"], TEXT)[0] == "for guests: 1\nquick: 1\n"
    assert call(["tagged", "quick", "--only", "tea"], TEXT)[0] == "Tea\n"
