import pytest
from test_main import run

PEOPLE = """table people
name, age
Ann, 31
Bo, 15
Cy, 40
end
"""

# The number of the first line behind the table.
LINE = PEOPLE.count("\n") + 1


def ask(*queries):
    return run(PEOPLE + "".join(query + "\n" for query in queries))


def test_example():
    out = "name\nAnn\nCy\n\n"
    queries = (
        "from people | where age >= 18 | save adults",
        "from adults | select name",
    )
    assert ask(*queries) == (out, 0)


def test_saving_prints_nothing_at_all():
    assert ask("from people | save copy", "from people | save copy") == ("", 0)


@pytest.mark.parametrize(
    "stages, out",
    [
        ("first 1 | save people", "name,age\nAnn,31\n"),
        ("first 1 | save PEOPLE", "name,age\nAnn,31\n"),
        ("first 1 | rename name as Who | select Who | save People", "Who\nAnn\n"),
    ],
)
def test_a_saved_table_takes_the_place_of_an_old_one(stages, out):
    assert ask(f"from people | {stages}", "from people") == (out + "\n", 0)


def test_a_saved_table_can_be_joined():
    queries = (
        "from people | first 1 | rename name as who, age as years | save one",
        "from people | join one on name = who",
    )
    assert ask(*queries) == ("name,age,years\nAnn,31,31\n\n", 0)


def test_a_saved_table_does_not_change_with_its_sources():
    text = (
        "table t\na\n1\nend\ntable u\nb, c\n1, x\nend\n"
        "from t | join u on a = b | save both\n"
        "from t | save copy\n"
        "table t\na\n2\nend\n"
        "table U\nb, c\n2, y\nend\n"
        "from both\nfrom copy\nfrom t\nfrom u\n"
    )
    out = "a,c\n1,x\n\na\n1\n\na\n2\n\nb,c\n2,y\n\n"
    assert run(text) == (out, 0)


def test_an_input_table_takes_the_place_of_a_saved_one():
    text = PEOPLE + "from people | save t\ntable T\na\n1\nend\nfrom t\n"
    assert run(text) == ("a\n1\n\n", 0)


def test_saved_values_stay_exact_and_keep_their_kind():
    queries = (
        'from people | first 1 | let third = 1 / 3 | let t = "7" | save x',
        'from x | let one = third * 3 | where one = 1 and t = "7" and t != 7',
    )
    out = "name,age,third,t,one\nAnn,31,0.33,7,1\n\n"
    assert ask(*queries) == (out, 0)


def test_a_table_without_rows_can_be_saved():
    queries = ("from people | first 0 | save none", "from none")
    assert ask(*queries) == ("name,age\n\n", 0)


@pytest.mark.parametrize(
    "query",
    [
        "from people | save",
        "from people | save 1",
        'from people | save "x"',
        "from people | save save",
        "from people | save from",
        "from people | save x y",
        "from people | save x, y",
        "from people | save x |",
        "from people | save x | first 1",
        "from people | save x | save y",
        "from people | Save x",
        "from pets | save x | select a",
        "from people | select save",
        "from save",
    ],
)
def test_bad_save(query):
    out = f"error line {LINE}: bad query\n\nerror line {LINE + 1}: unknown table x\n\n"
    assert ask(query, "from x") == (out, 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from pets | save people", "unknown table pets"),
        ("from people | where x = 1 | save people", "unknown column x"),
        ("from people | let y = name + 1 | save people", "not a number: Ann"),
    ],
)
def test_a_query_with_an_error_saves_nothing(query, message):
    error = f"error line {LINE}: {message}\n\n"
    kept = "name,age\nAnn,31\nBo,15\nCy,40\n\n"
    assert ask(query, "from people") == (error + kept, 1)
