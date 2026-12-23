import pytest
from test_main import PEOPLE, run


def test_capitals_make_no_difference():
    query = "from People | select AGE\n"
    assert run(PEOPLE + query) == ("age\n31\n25\n\n", 0)


@pytest.mark.parametrize(
    "query, result",
    [
        ("from PEOPLE", "Name,aGe\nBo,25"),
        ("from people | select age, NAME", "aGe,Name\n25,Bo"),
        ("from people | select AGE, name, Age, NAME", "aGe,Name\n25,Bo"),
        ("from people | select NAME, age | select name", "Name\nBo"),
        ("from people | where AGE = age | select name", "Name\nBo"),
        ('from people | where name = "Bo"', "Name,aGe\nBo,25"),
    ],
)
def test_headings_are_written_as_in_the_input_table(query, result):
    table = "table pEOPLE\nName, aGe\nBo, 25\nend\n"
    assert run(f"{table}{query}\n") == (f"{result}\n\n", 0)


@pytest.mark.parametrize(
    "query, complaint",
    [
        ("from NoBody", "unknown table NoBody"),
        ("from people | select AGEE", "unknown column AGEE"),
        ("from people | select Xy, xY", "unknown column Xy"),
        ("from people | where AGE = Agee", "unknown column Agee"),
    ],
)
def test_unknown_names_are_shown_as_the_query_writes_them(query, complaint):
    assert run(PEOPLE + query + "\n") == (f"error line 6: {complaint}\n\n", 1)


def test_later_table_replaces_one_with_the_same_name():
    text = PEOPLE + "table PEOPLE\nPet\nRex\nend\nfrom People\n"
    assert run(text) == ("Pet\nRex\n\n", 0)


@pytest.mark.parametrize(
    "miscased",
    [
        "From people",
        "FROM people",
        "from people | Select age",
        "from people | WHERE age = 25",
    ],
)
def test_words_of_the_language_are_small(miscased):
    assert run(PEOPLE + miscased + "\n") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize("condition", ['name = "bo"', 'name = "BO"'])
def test_quoted_texts_are_not_names(condition):
    query = f"from people | where {condition}\n"
    assert run(PEOPLE + query) == ("name,age\n\n", 0)


def test_cells_are_not_names():
    text = "table t\na, b\nBo, bo\nend\nfrom t | where a = b\n"
    assert run(text) == ("a,b\n\n", 0)
