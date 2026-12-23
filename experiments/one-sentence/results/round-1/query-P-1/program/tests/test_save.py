import pytest
from test_main import PEOPLE, run

ALL = "name,age\nAnn,31\nBo,25\n\n"


def test_example():
    queries = (
        "from people | where age >= 30 | save adults\n"
        "from adults | select name\n"
    )
    assert run(PEOPLE + queries) == ("name\nAnn\n\n", 0)


def test_save_prints_nothing_at_all():
    assert run(PEOPLE + "from people | save copy\n") == ("", 0)


def test_save_between_other_queries_adds_no_line():
    queries = "from people\nfrom people | save copy\nfrom copy\n"
    assert run(PEOPLE + queries) == (ALL + ALL, 0)


@pytest.mark.parametrize(
    "ending",
    [
        "save",
        "save a b",
        "save a |",
        "save a | select name",
        "save a | save b",
        "select name | save a | where x = 1",
        "save from",
        "save table",
        "save end",
        "save select",
        "save 1a",
        'save "a"',
        "Save a",
    ],
)
def test_bad_save(ending):
    out, code = run(f"{PEOPLE}from people | {ending}\n")
    assert (out, code) == ("error line 6: bad query\n\n", 1)


def test_bad_save_comes_before_unknown_table():
    out, _ = run("from nobody | save a | save b\n")
    assert out == "error line 1: bad query\n\n"


@pytest.mark.parametrize(
    "failing, message",
    [
        ("from nobody | save people", "unknown table nobody"),
        ("from people | select x | save people", "unknown column x"),
        ("from people | where name > 1 + name | save people",
         "not a number: Ann"),
        ("from people | let age = 1 | save people", "duplicate column age"),
    ],
)
def test_failed_query_saves_nothing(failing, message):
    out, code = run(f"{PEOPLE}{failing}\nfrom people\n")
    assert (out, code) == (f"error line 6: {message}\n\n{ALL}", 1)


def test_saved_table_replaces_the_one_it_reads():
    queries = "from people | first 1 | save PEOPLE\nfrom People\n"
    assert run(PEOPLE + queries) == ("name,age\nAnn,31\n\n", 0)


def test_saved_table_can_be_joined_with_itself_and_replaced():
    queries = (
        "from people | rename name as other | save ages\n"
        "from people | join ages on age = age | save ages\n"
        "from ages\n"
    )
    out = "name,age,other\nAnn,31,Ann\nBo,25,Bo\n\n"
    assert run(PEOPLE + queries) == (out, 0)


def test_saved_table_does_not_follow_its_sources():
    text = (
        f"{PEOPLE}from people | save copy\n"
        "table people\nx\n1\nend\n"
        "from copy\nfrom people\n"
    )
    assert run(text) == (ALL + "x\n1\n\n", 0)


def test_input_table_replaces_a_saved_one():
    text = f"{PEOPLE}from people | save t\ntable T\nx\n1\nend\nfrom t\n"
    assert run(text) == ("x\n1\n\n", 0)


def test_saved_values_are_not_rounded_and_keep_their_kind():
    text = (
        'table t\na, b\n1, "2"\nend\n'
        "from t | let third = a / 3 | save u\n"
        "from u | let whole = third * 3 | select whole, third\n"
        "from u | where b = 2\n"
    )
    assert run(text) == ("whole,third\n1,0.33\n\na,b,third\n\n", 0)


def test_save_is_not_a_reserved_word():
    text = "table save\nsave\n1\nend\nfrom save | select save | save save\n"
    assert run(text + "from save\n") == ("save\n1\n\n", 0)
