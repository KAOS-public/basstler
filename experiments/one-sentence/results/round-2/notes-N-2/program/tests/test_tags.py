import pytest

from test_main import call, run

TEXT = (
    "# Soup\ntags: Quick, for  guests\n"
    "# Cake\n"
    "# Apple \t Pie\ntags: FOR GUESTS,cheap\n"
    "# Bread\ntags: quick\n"
).encode()


def assert_answers(arguments, output, data=TEXT):
    assert call(arguments, data) == (output.encode(), 0)


def test_show_prints_tags_in_their_order_among_the_information():
    text = b"# Soup\ntags:\tquick ,  for \t guests,a: b  \nserves: 1\n- x: 1\n"
    shown = "# Soup\ntags: quick, for guests, a: b\nserves: 1\n- x: 1\n"
    assert_answers(["show"], shown, text)
    assert_answers(["show"], shown, shown.encode())
    assert_answers(["scale", "2"], shown.replace("1", "2"), text)


@pytest.mark.parametrize(
    "value",
    ["", ",", "quick,", ",quick", "quick,,cheap", "quick, \t,cheap",
     "quick,quick", "for guests, a, For \t GUESTS"],
)
def test_bad_tags(value):
    result = run("check", f"# A\ntags: {value}\n".encode())
    assert result == (b"line 2: bad value\n", 1)


@pytest.mark.parametrize(
    "text, message",
    [
        ("tags: a", "line 1: no recipe yet"),
        ("# A\n- salt\ntags: a", "line 3: too late"),
        ("# A\ntags: a\ntags: ,", "line 3: given twice"),
    ],
)
def test_wrong_tags_line(text, message):
    assert run("tags", text.encode()) == (f"{message}\n".encode(), 1)


def test_json_has_tags_between_time_and_ingredients():
    text = b'# A\ntags: quick, for  "guests"\ntime: 5 min\n# B\n'
    line = (
        r'[{"title":"A","time":5,"tags":["quick","for \"guests\""],'
        '"ingredients":[],"steps":[]},'
        '{"title":"B","ingredients":[],"steps":[]}]\n'
    )
    assert_answers(["json"], line, text)


def test_tags_counts_recipes_sorted_by_name_in_the_first_spelling():
    assert_answers(["tags"], "cheap: 1\nfor guests: 2\nQuick: 2\n")


@pytest.mark.parametrize(
    "tag, output",
    [
        ("quick", "Soup\nBread\n"),
        (" For \t guests ", "Soup\nApple Pie\n"),
        ("slow", "nothing\n"),
        ("quick, for guests", "nothing\n"),
        ("", "nothing\n"),
        (" \t ", "nothing\n"),
    ],
)
def test_tagged(tag, output):
    assert_answers(["tagged", tag], output)


@pytest.mark.parametrize("command", [["tags"], ["tagged", "a"]])
@pytest.mark.parametrize("text", [b"", b"# Tea\n"])
def test_without_tags(command, text):
    assert_answers(command, "nothing\n", text)


@pytest.mark.parametrize(
    "arguments, output",
    [
        (["tags", "--only", "soup"], "for guests: 1\nQuick: 1\n"),
        (["--only", "Bread", "tagged", "quick"], "Bread\n"),
        (["tagged", "quick", "--only", "Cake"], "nothing\n"),
    ],
)
def test_only(arguments, output):
    assert_answers(arguments, output)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["tags", "x"], "usage: too many arguments"),
        (["tagged"], "usage: missing argument"),
        (["tagged", "a", "b"], "usage: too many arguments"),
    ],
)
def test_wrong_call(arguments, message):
    assert call(arguments, b"wrong") == (f"{message}\n".encode(), 2)
