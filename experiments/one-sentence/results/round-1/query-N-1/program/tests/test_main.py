import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"

PEOPLE = """table people
name, age
Ann, 31
Bo, 25
end
"""


def run(text):
    result = subprocess.run(
        [sys.executable, str(MAIN)], input=text, capture_output=True, text=True
    )
    assert result.stderr == ""
    return result.stdout, result.returncode


def ask(query):
    return run(PEOPLE + query + "\n")


def test_example():
    assert ask("from people | select age") == ("age\n31\n25\n\n", 0)


def test_from_alone_prints_the_whole_table():
    assert ask("from people") == ("name,age\nAnn,31\nBo,25\n\n", 0)


def test_select_orders_columns_and_ignores_repetitions():
    out = "age,name\n31,Ann\n25,Bo\n\n"
    assert ask("from people | select age, name, age") == (out, 0)


def test_stages_follow_one_another():
    query = "from people | select age, name | select name"
    assert ask(query) == ("name\nAnn\nBo\n\n", 0)


def test_spaces_and_blank_lines_mean_nothing():
    text = (
        "\n  table   t_1  \n\n a ,b \n  New  York ,  007 \n\n  end \n"
        "  \n\tfrom t_1|select b ,a  \n"
    )
    assert run(text) == ("b,a\n7,New  York\n\n", 0)


def test_table_without_rows():
    assert run("table t\na\nend\nfrom t\n") == ("a\n\n", 0)


def test_no_input():
    assert run("") == ("", 0)


@pytest.mark.parametrize(
    "query",
    [
        "people",
        "from",
        "from 1a",
        "from people select age",
        "from people |",
        "from people | select",
        "from people | select age,",
        "from people | select age name",
        "from people | select ,age",
        "from people || select age",
        "from people | drop age",
        "from people | select _age",
        "from people | select agé",
        "from people | select from",
        "from select",
        "From people",
        "table",
        "table people | select age",
        "end",
    ],
)
def test_bad_query(query):
    assert ask(query) == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from pets", "unknown table pets"),
        ("from PetS", "unknown table PetS"),
        ("from PEOPLE | select AGEE", "unknown column AGEE"),
        ("from people | where Nme = 1", "unknown column Nme"),
        ("from people | select AGE | select Name", "unknown column Name"),
        ("from pets | select x", "unknown table pets"),
        ("from pets | select", "bad query"),
        ("from people | select x | oops", "bad query"),
        ("from people | select age, x, y", "unknown column x"),
        ("from people | select age | select name", "unknown column name"),
        ("from people | select x | select y", "unknown column x"),
    ],
)
def test_errors(query, message):
    assert ask(query) == (f"error line 6: {message}\n\n", 1)


def test_table_must_be_defined_above():
    out = "error line 1: unknown table people\n\n"
    assert run("from people\n" + PEOPLE) == (out, 1)


def test_lines_are_counted_with_blanks_and_tables_and_work_goes_on():
    text = "\nfrom x\n\n" + PEOPLE + "nonsense\nfrom people | select name\n"
    out = (
        "error line 2: unknown table x\n\n"
        "error line 9: bad query\n\n"
        "name\nAnn\nBo\n\n"
    )
    assert run(text) == (out, 1)


ITEMS = """table items
id, v, w
a, 3.50, 3.5
b, -2, 7
c, Z, a
d, 7, 7
e, New  York, x|y
end
"""


def ids_where(condition):
    out, code = run(ITEMS + f"from items | where {condition} | select id\n")
    assert code == 0
    return "".join(out.split()[1:])


@pytest.mark.parametrize(
    "condition, ids",
    [
        ("v = 3.5", "a"),
        ("v = w", "ad"),
        ("v != w", "bce"),
        ("v < 3.5", "b"),
        ("v <= 3.5", "ab"),
        ("v > 3.5", "cde"),
        ("v >= 7", "cde"),
        ("v=-2", "b"),
        ("-3<v", "abcde"),
        ('v = "7"', ""),
        ('v != "7"', "abcde"),
        ("v = 007.0", "d"),
        ('v < "a"', "abcde"),
        ('v > "New"', "ce"),
        ('v = "New  York"', "e"),
        ('v = "New York"', ""),
        ('v = " Z"', ""),
        ('w = "x|y"', "e"),
        ('"Z" < "a"', "abcde"),
        ("1 = 2", ""),
        ('99999999999999999999 < "0"', "abcde"),
        ("0.10000000000000000001 = 0.1", ""),
        ("v > 0 | where v < 5", "a"),
    ],
)
def test_where(condition, ids):
    assert ids_where(condition) == ids


def test_where_keeps_all_columns():
    out = "id,v,w\na,3.5,3.5\n\n"
    assert run(ITEMS + 'from items|where id="a"\n') == (out, 0)


@pytest.mark.parametrize(
    "stage",
    [
        "where",
        "where age",
        "where age =",
        "where = 1",
        "where age 1",
        "where age == 1",
        "where age < = 1",
        "where age <> 1",
        "where age ! 1",
        "where age = 1 2",
        "where age = - 2",
        "where age = --2",
        "where age = +2",
        "where age = .5",
        "where age = 2.",
        "where age = 2 .5",
        "where age = 1a",
        "where age = ١",
        'where age = """',
        'where age = "',
        'where age = "a',
        'where age = "a"b"',
        "where age = 'a'",
        "where where = 1",
        "where age = select",
        "where age is",
        "where age is not",
        "where age missing",
        "where age not missing",
        "where age is 1",
        "where age is not 1",
        "where age not is missing",
        "where age is not not missing",
        "where age is missing 1",
        "where age is Missing",
        "where age IS missing",
        "where age = missing",
        "where is missing",
        "where missing is missing",
        "select is",
        "select not",
        "select missing",
        "select where",
        'select "age"',
        "select 1",
    ],
)
def test_bad_where(stage):
    assert ask(f"from people | {stage}") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | where x = y", "unknown column x"),
        ("from people | where 1 = y", "unknown column y"),
        ("from people | select age | where name = 1", "unknown column name"),
        ("from people | where x = 1 | where", "bad query"),
    ],
)
def test_where_errors(query, message):
    assert ask(query) == (f"error line 6: {message}\n\n", 1)


def test_unknown_column_in_where_without_rows():
    out = "error line 4: unknown column x\n\n"
    assert run("table t\na\nend\nfrom t | where x = 1\n") == (out, 1)


MIXED = """table People
Name, AGE
Bo, 25
bo, 31
end
"""


@pytest.mark.parametrize(
    "query, out",
    [
        ("from people", "Name,AGE\nBo,25\nbo,31\n"),
        ("from PEOPLE | select age", "AGE\n25\n31\n"),
        ("from People | select age, Age, name, AGE", "AGE,Name\n25,Bo\n31,bo\n"),
        ("from people | select NAME | select name", "Name\nBo\nbo\n"),
        ("from people | where aGe > 30 | select nAmE", "Name\nbo\n"),
        ('from people | where name = "Bo" | select age', "AGE\n25\n"),
        ('from people | where name = "BO" | select age', "AGE\n"),
        ('from people | where "bo" != "Bo" | select age', "AGE\n25\n31\n"),
    ],
)
def test_case_of_names_makes_no_difference(query, out):
    assert run(MIXED + query + "\n") == (out + "\n", 0)


@pytest.mark.parametrize(
    "query",
    [
        "From people",
        "FROM people",
        "from people | Select age",
        "from people | WHERE age = 1",
    ],
)
def test_words_of_the_language_are_small(query):
    assert ask(query) == ("error line 6: bad query\n\n", 1)


def test_capital_words_of_the_language_are_names():
    text = "table From\nSelect\n1\nEND\nend\nfrom From | select Select\n"
    assert run(text) == ("Select\n1\nEND\n\n", 0)


GAPS = """table gaps
id, v, w
a, 1, 1
b, , 2
c, 3,
d,,
e, x, y
end
"""


@pytest.mark.parametrize(
    "condition, ids",
    [
        ("v = w", "a"),
        ("v != w", "e"),
        ("v < w", "e"),
        ("v <= w", "ae"),
        ("v > w", ""),
        ("v >= w", "a"),
        ("v != 1", "ce"),
        ("1 != v", "ce"),
        ('v < "z"', "ace"),
        ('v = ""', ""),
        ('v != ""', ""),
        ('"" = ""', ""),
        ('"" < 1', ""),
        ("v is missing", "bd"),
        ("v is not missing", "ace"),
        ("w is missing", "cd"),
        ('"" is missing', "abcde"),
        ('"" is not missing', ""),
        ('" " is missing', ""),
        ("0 is missing", ""),
        ("0 is not missing", "abcde"),
        ("v is not missing | where w is missing", "c"),
    ],
)
def test_missing_values(condition, ids):
    out, code = run(GAPS + f"from gaps | where {condition} | select id\n")
    assert code == 0
    assert "".join(out.split()[1:]) == ids


def test_missing_values_print_as_nothing():
    text = "table t\na, b, c\nCy, , Oslo\n , ,\n\nend\nfrom t\n"
    assert run(text) == ("a,b,c\nCy,,Oslo\n,,\n\n", 0)


def test_a_row_with_only_a_missing_value_prints_as_an_empty_line():
    text = "table t\na, b\n1,\n2, z\nend\nfrom t | select b\n"
    assert run(text) == ("b\n\nz\n\n", 0)


def test_unknown_column_in_is_missing():
    assert ask("from people | where x is missing") == (
        "error line 6: unknown column x\n\n",
        1,
    )


TOWNS = """table towns
id, city, age
a, Oslo, 31
b, Bonn, 40
c, Oslo, 25
d, , 50
e, 7, 3.50
f, bonn, 3.5
g, Oslo,
h, , 9
i, Oslo, 25.0
end
"""


def ids_sorted(stages):
    out, code = run(TOWNS + f"from towns | {stages} | select id\n")
    assert code == 0
    return "".join(out.split()[1:])


@pytest.mark.parametrize(
    "stages, ids",
    [
        # Numbers by value, missing last, equal rows as they came in.
        ("sort age", "efhciabdg"),
        ("sort age desc", "dbacihefg"),
        # Numbers before texts, capitals before small letters.
        ("sort city", "ebacgifdh"),
        ("sort city desc", "facgibedh"),
        ("sort city desc, age", "fciagbehd"),
        ("sort city, age desc", "ebacigfdh"),
        ("sort city desc, age desc", "facigbedh"),
        # A second mention changes nothing, also not the direction.
        ("sort age, AGE desc", "efhciabdg"),
        ("sort age desc, age", "dbacihefg"),
        ("sort city, age, city desc", "ebciagfhd"),
        # A later sort decides first; the earlier order stays among equals.
        ("sort age | sort city", "ebciagfhd"),
        ("where city = \"Oslo\" | sort Age desc", "acig"),
    ],
)
def test_sort(stages, ids):
    assert ids_sorted(stages) == ids


def test_sort_example_keeps_columns():
    text = "table people\ncity, age\nA, 30\nB, 40\n2, 1\nB, 020\nend\n"
    out = "city,age\nB,20\nB,40\nA,30\n2,1\n\n"
    assert run(text + "from people | sort city desc, age\n") == (out, 0)


def test_sort_table_without_rows():
    assert run("table t\na\nend\nfrom t | sort a desc\n") == ("a\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "sort",
        "sort desc",
        "sort age,",
        "sort ,age",
        "sort age name",
        "sort age desc name",
        "sort age desc desc",
        "sort age, desc",
        "sort age DESC",
        "sort age asc",
        "Sort age",
        "sort 1",
        'sort "age"',
        "sort sort",
        "select sort",
        "select desc",
        "where desc = 1",
    ],
)
def test_bad_sort(stage):
    assert ask(f"from people | {stage}") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | sort x, y", "unknown column x"),
        ("from people | sort age, Y desc, x", "unknown column Y"),
        ("from people | select age | sort name", "unknown column name"),
        ("from people | sort x | sort", "bad query"),
    ],
)
def test_sort_errors(query, message):
    assert ask(query) == (f"error line 6: {message}\n\n", 1)


@pytest.mark.parametrize(
    "query, message",
    [
        # A malformed query is a bad query, whatever else is wrong.
        ("from pets | select x | sort", "bad query"),
        ("from people | where x = 1 | select from", "bad query"),
        # The table comes before the stages, an earlier stage before a later one.
        ("from pets | where x = 1", "unknown table pets"),
        ("from people | where x = 1 | select y", "unknown column x"),
        ("from people | sort age | where y = 1 | sort x", "unknown column y"),
        # Names are checked also when an earlier stage has left no rows.
        ("from people | where 1 = 2 | where x = y", "unknown column x"),
        ("from people | where 1 = 2 | sort age, x", "unknown column x"),
        ("from people | where 1 = 2 | select x", "unknown column x"),
        # Also when the other side is missing.
        ('from people | where "" = x', "unknown column x"),
    ],
)
def test_first_error_found(query, message):
    assert ask(query) == (f"error line 6: {message}\n\n", 1)


def test_queries_below_an_error_run_as_if_it_were_not_there():
    queries = [
        "from people | sort age | where x = 1",
        "from people | select name | sort age",
        "from people",
    ]
    out = (
        "error line 6: unknown column x\n\n"
        "error line 7: unknown column age\n\n"
        "name,age\nAnn,31\nBo,25\n\n"
    )
    assert run(PEOPLE + "\n".join(queries) + "\n") == (out, 1)


CITIES = """table people
name, city, age
Ann, Oslo, 31
Bo, Rome, 25
end
"""


@pytest.mark.parametrize(
    "stages, header",
    [
        ("rename name as who", "who,city,age"),
        ("rename age as years, name as who", "who,city,years"),
        ("rename name as city, city as name", "city,name,age"),
        ("rename name as city, city as age, age as name", "city,age,name"),
        ("rename NAME as Who", "Who,city,age"),
        ("rename name as Name", "Name,city,age"),
        ("rename name as name", "name,city,age"),
        ("rename name as x | rename X as y", "y,city,age"),
    ],
)
def test_rename(stages, header):
    out = f"{header}\nAnn,Oslo,31\nBo,Rome,25\n\n"
    assert run(CITIES + f"from people | {stages}\n") == (out, 0)


def test_later_stages_use_the_new_names():
    query = "from people | rename name as city, city as name | select name\n"
    assert run(CITIES + query) == ("name\nOslo\nRome\n\n", 0)


def test_rename_leaves_the_table_as_it_was():
    text = CITIES + "from people | rename name as who\nfrom people | select name\n"
    out = "who,city,age\nAnn,Oslo,31\nBo,Rome,25\n\nname\nAnn\nBo\n\n"
    assert run(text) == (out, 0)


@pytest.mark.parametrize(
    "stage",
    [
        "rename",
        "rename name",
        "rename name as",
        "rename name who",
        "rename name As who",
        "rename name as who,",
        "rename name as who age as years",
        "rename name as as",
        "rename as as who",
        "rename name as rename",
        "rename name as 1",
        'rename name as "who"',
        "rename name as a, name as b",
        "rename name as a, NAME as a",
        "rename nothing as a, Nothing as b",
        "select as",
        "select rename",
    ],
)
def test_bad_rename(stage):
    assert ask(f"from people | {stage}") == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, message",
    [
        ("rename Nme as a, other as b", "unknown column Nme"),
        ("rename name as age, other as b", "unknown column other"),
        ("rename name as age", "duplicate column age"),
        ("rename name as AGE", "duplicate column age"),
        ("rename age as NAME", "duplicate column NAME"),
        ("rename name as x, age as X", "duplicate column X"),
        ("rename name as age | select nothing", "duplicate column age"),
        ("select nothing | rename name as age", "unknown column nothing"),
    ],
)
def test_rename_errors(stages, message):
    assert ask(f"from people | {stages}") == (f"error line 6: {message}\n\n", 1)


def test_the_leftmost_second_column_is_reported():
    query = "from people | rename name as b, city as c, age as B\n"
    assert run(CITIES + query) == ("error line 6: duplicate column B\n\n", 1)
    query = "from people | rename name as age, city as AGE\n"
    assert run(CITIES + query) == ("error line 6: duplicate column AGE\n\n", 1)


def test_duplicate_column_without_rows():
    text = "table t\na, b\nend\nfrom t | rename a as b\n"
    assert run(text) == ("error line 4: duplicate column b\n\n", 1)
