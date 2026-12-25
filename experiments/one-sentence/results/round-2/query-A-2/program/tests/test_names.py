import pytest

from test_main import PEOPLE, run


def test_example():
    assert run(PEOPLE + "from People | select AGE\n") == ("age\n31\n25\n\n", 0)


def test_headings_are_written_as_in_the_input_table():
    text = "table People\nName, AGE\nAnn, 31\nend\n"
    out = run(text + "from people\nfrom PEOPLE | select age, NAME | select Age\n")
    assert out == ("Name,AGE\nAnn,31\n\nAGE\n31\n\n", 0)


def test_where_finds_columns_in_any_letters():
    query = 'from people | where AGE > 30 | where Name = "Ann"\n'
    assert run(PEOPLE + query) == ("name,age\nAnn,31\n\n", 0)


def test_texts_and_cells_keep_their_letters():
    query = 'from people | where name = "bo"\n'
    assert run(PEOPLE + query) == ("name,age\n\n", 0)


def test_select_ignores_repetitions_in_other_letters():
    out = run(PEOPLE + "from people | select AGE, name, age, Name\n")
    assert out == ("age,name\n31,Ann\n25,Bo\n\n", 0)


def test_later_table_replaces_one_of_the_same_name():
    text = "table T\na\n1\nend\ntable t\nb\n2\nend\nfrom T\n"
    assert run(text) == ("b\n2\n\n", 0)


def test_columns_of_the_same_name_mean_the_first():
    text = "table t\nA,a\n1,2\nend\nfrom t | select a\n"
    assert run(text) == ("A\n1\n\n", 0)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from NoBody", "unknown table NoBody"),
        ("from People | select AGEE", "unknown column AGEE"),
        ("from people | select Nope, NOPE", "unknown column Nope"),
        ("from people | where 1 = Agee", "unknown column Agee"),
        ("From people", "bad query"),
        ("FROM people", "bad query"),
        ("from people | Select age", "bad query"),
        ("from people | WHERE age = 31", "bad query"),
    ],
)
def test_errors(query, message):
    assert run(PEOPLE + query + "\n") == (f"error line 6: {message}\n\n", 1)


def test_words_of_tables_are_small_letters():
    text = "table t\na\nEnd\nend\nfrom t\nTable u\n"
    out = run(text)
    assert out == ("a\nEnd\n\nerror line 6: bad query\n\n", 1)
