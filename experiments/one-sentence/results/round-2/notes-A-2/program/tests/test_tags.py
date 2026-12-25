import pytest
from test_main import assert_output, run_main

TEXT = "# Soup\ntags: quick, for guests\n# Bread\n# Salad\ntags: Quick\n"


def test_show_prints_tags_in_the_order_of_the_line():
    text = "# Soup\n tags :\t b  ,a,  for \t guests \nserves: 2\n"
    output = "# Soup\ntags: b, a, for guests\nserves: 2\n"
    assert_output("show", text, output)


@pytest.mark.parametrize(
    "value",
    [
        "",
        ",",
        "quick,,cheap",
        ",quick",
        "quick,",
        "quick, \t ,cheap",
        "quick, quick",
        "quick, cheap, QUICK",
        "for guests, For \t guests",
    ],
)
def test_bad_tags(value):
    assert_output("check", f"# Soup\ntags: {value}\n", "line 2: bad value\n", 1)


@pytest.mark.parametrize(
    "text, error",
    [
        ("tags: a", "line 1: no recipe yet"),
        ("# A\n- x\ntags: a", "line 3: too late"),
        ("# A\ntags: a\ntags: b", "line 3: given twice"),
    ],
)
def test_tags_line_in_a_wrong_place(text, error):
    assert_output("check", text, error + "\n", 1)


def test_json_has_tags_between_time_and_ingredients():
    text = "# A\ntags: quick, for \"us\"\ntime: 5 min\n"
    output = (
        '[{"title":"A","time":5,"tags":["quick","for \\"us\\""],'
        '"ingredients":[],"steps":[]}]\n'
    )
    assert_output("json", text, output)


def test_scale_keeps_the_tags():
    text = "# A\ntags: x\nserves: 1\n"
    assert_output("scale 2", text, "# A\ntags: x\nserves: 2\n")


def test_tags_counts_recipes():
    assert_output("tags", TEXT, "for guests: 1\nquick: 2\n")


def test_tags_are_sorted_and_spelled_as_first_written():
    text = "# A\ntags: b, Zoo\n# B\ntags: apple, B\n"
    assert_output("tags", text, "apple: 1\nb: 2\nZoo: 1\n")


@pytest.mark.parametrize("text", ["", "# Soup\n- salt\n"])
def test_tags_without_any_tag(text):
    assert_output("tags", text, "nothing\n")


def test_tags_of_one_recipe():
    assert_output("tags --only salad", TEXT, "Quick: 1\n")


@pytest.mark.parametrize(
    "tag, output",
    [
        ("quick", "Soup\nSalad\n"),
        (" FOR \t guests ", "Soup\n"),
        ("for", "nothing\n"),
        ("quick, for guests", "nothing\n"),
        ("", "nothing\n"),
        (" \t ", "nothing\n"),
    ],
)
def test_tagged(tag, output):
    result = run_main(["tagged", tag], TEXT.encode())
    assert (result.returncode, result.stdout.decode()) == (0, output)


def test_tagged_needs_a_tag():
    result = run_main(["tagged"])
    assert (result.returncode, result.stderr) == (2, b"usage: missing argument\n")
