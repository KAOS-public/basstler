import subprocess
import sys
from pathlib import Path

import pytest

import values
from query import parse_query
from table import Table

MAIN = Path(__file__).resolve().parent.parent / "main.py"
PEOPLE = "table people\nname, age\nAnn, 31\nBo, 25\nend\n"  # lines 1-5


def run(text, *arguments):
    done = subprocess.run([sys.executable, str(MAIN), *arguments], input=text,
                          capture_output=True, text=True)
    assert done.stderr == ""
    return done.returncode, done.stdout


def check_error(query, message):
    assert run(PEOPLE + query + "\n") == (1, f"error line 6: {message}\n\n")


def test_example():
    assert run(PEOPLE + "from people | select age\n") == (0, "age\n31\n25\n\n")


def test_no_input():
    assert run("") == (0, "")


def test_from_alone_prints_whole_table():
    assert run(PEOPLE + "from people") == (0, "name,age\nAnn,31\nBo,25\n\n")


def test_select_orders_and_ignores_repetitions():
    query = "from people | select age, name, age\n"
    assert run(PEOPLE + query) == (0, "age,name\n31,Ann\n25,Bo\n\n")


def test_stages_chain():
    query = "from people | select age, name | select name\n"
    assert run(PEOPLE + query) == (0, "name\nAnn\nBo\n\n")


def test_spaces_and_blank_lines_mean_nothing():
    text = ("\n  table   t \n\n a ,b_2 \n  x y  ,  007 \n\n end \n\n"
            "\t from t|select b_2 ,a  \n")
    assert run(text) == (0, "b_2,a\n7,x y\n\n")


def test_table_without_rows():
    assert run("table t\na\nend\nfrom t\n") == (0, "a\n\n")


@pytest.mark.parametrize("query", [
    "from", "people", "end", "table", "From people", "from people |",
    "from people select age", "from people | select", "from people | order age",
    "from people | select age,", "from people | select ,age",
    "from people | select age name", "from people || select age",
    "from 1people", "from _a", "from pe-ople", "from select",
    "from people | select from", "from people | select âge",
])
def test_bad_query(query):
    check_error(query, "bad query")


def test_bad_query_goes_before_other_errors():
    check_error("from nobody | select x |", "bad query")


def test_unknown_table_goes_before_unknown_column():
    check_error("from nobody | select x", "unknown table nobody")


def test_leftmost_unknown_column():
    check_error("from people | select age, x, y", "unknown column x")


def test_dropped_column_is_unknown_later():
    check_error("from people | select age | select name",
                "unknown column name")


def test_table_must_be_defined_above():
    expected = "error line 1: unknown table people\n\n"
    assert run("from people\n" + PEOPLE) == (1, expected)


def test_work_goes_on_after_an_error_and_lines_are_all_counted():
    text = "\n" + PEOPLE + "bad\nfrom people | select name\n\nfrom x\n"
    expected = ("error line 7: bad query\n\nname\nAnn\nBo\n\n"
                "error line 10: unknown table x\n\n")
    assert run(text) == (1, expected)


MIXED = "table t\nv\n-2\n7\n3.50\nZ\na\n.5\n5.\n- 1\n+1\nx | y\nend\n"


def kept(condition):
    """Return the cells of MIXED that the condition keeps."""
    code, output = run(MIXED + f"from t | where {condition}\n")
    assert code == 0
    return output.splitlines()[1:-1]


@pytest.mark.parametrize("condition, cells", [
    ("v = 3.5", ["3.5"]),
    ("v = 007.0", ["7"]),
    ('v = "7"', []),
    ('v = "3.50"', []),
    ("v < 3.5", ["-2"]),
    ("v <= 3.5", ["-2", "3.5"]),
    ("v > 3.5", ["7", "Z", "a", ".5", "5.", "- 1", "+1", "x | y"]),
    ("v >= 7", ["7", "Z", "a", ".5", "5.", "- 1", "+1", "x | y"]),
    ('v < "+"', ["-2", "7", "3.5"]),
    ('v > "Z"', ["a", "x | y"]),
    ('v = "x | y"', ["x | y"]),
    ('v = "x  | y"', []),
    ('v = " a"', []),
    ("v=-2", ["-2"]),
    ('"a"=v', ["a"]),
])
def test_where_compares(condition, cells):
    assert kept(condition) == cells


@pytest.mark.parametrize("condition, holds", [
    ("2 < 10", True), ('"2" < "10"', False), ('"Z" < "a"', True),
    ('"ab" < "b"', True), ('"a" < "ab"', True), ('999 < "0"', True),
    ('7 = "7"', False), ('7 != "7"', True), ("-0 = 0", True),
    ("0.10000000000000000001 > 0.1", True),
    ("100000000000000000001 != 100000000000000000000", True),
])
def test_where_constants(condition, holds):
    assert len(kept(condition)) == (10 if holds else 0)


def test_where_example_chains():
    query = 'from people | where age >= 30 | where name != "Bo"\n'
    assert run(PEOPLE + query) == (0, "name,age\nAnn,31\n\n")


def test_where_compares_columns_by_value():
    text = "table t\na, b\n1.0, 1\n2, 3\nend\nfrom t|where a=b|select a\n"
    assert run(text) == (0, "a\n1\n\n")


@pytest.mark.parametrize("query", [
    "from where", "from people | select where", "from people | where",
    "from people | where age", "from people | where age =",
    "from people | where = 1", "from people | where age 1",
    "from people | where age == 1", "from people | where age < = 1",
    "from people | where age ! = 1", "from people | where age <> 1",
    'from people | where name = "Bo', 'from people | where name = Bo"',
    'from people | where name = "a"b"', "from people | where name = 'Bo'",
    "from people | where age = - 1", "from people | where age = +1",
    "from people | where age = .5", "from people | where age = 5.",
    "from people | where age = 1e3", "from people | where age = --1",
    "from people | where age = ١", "from people | where select = 1",
    "from people | where age = 1 2", "from people | where age = 1 where",
    'from people | select "age"', "from people | where age \"=\" 1",
])
def test_where_bad_query(query):
    check_error(query, "bad query")


@pytest.mark.parametrize("query, column", [
    ("from people | where x = y", "x"),
    ("from people | where 1 = y", "y"),
    ("from people | select age | where name = 1", "name"),
    ("from people | where age > 99 | where z = 1", "z"),
])
def test_where_unknown_column(query, column):
    check_error(query, f"unknown column {column}")


def test_where_unknown_column_in_table_without_rows():
    text = "table t\na\nend\nfrom t | where b = 1\n"
    assert run(text) == (1, "error line 4: unknown column b\n\n")


@pytest.mark.parametrize("query", [
    "from People | select AGE", "from PEOPLE | select Age, age, AGE",
    "from people | select AGE, Name | select aGe",
])
def test_capitals_make_no_difference_and_heading_is_as_created(query):
    assert run(PEOPLE + query) == (0, "age\n31\n25\n\n")


def test_heading_keeps_the_capitals_of_the_input_table():
    text = ("table MyTable\nFirstName, AGE\nAnn, 31\nend\n"
            "from mytable\nfrom MYTABLE | select age, firstname\n")
    expected = "FirstName,AGE\nAnn,31\n\nAGE,FirstName\n31,Ann\n\n"
    assert run(text) == (0, expected)


def test_where_columns_ignore_capitals():
    query = 'from people | where AGE >= 30 | where Name = "Ann"\n'
    assert run(PEOPLE + query) == (0, "name,age\nAnn,31\n\n")


@pytest.mark.parametrize("condition", ['name = "bo"', '"Bo" = "bo"'])
def test_capitals_matter_in_cells_and_quoted_texts(condition):
    query = f"from people | where {condition}\n"
    assert run(PEOPLE + query) == (0, "name,age\n\n")


@pytest.mark.parametrize("query, message", [
    ("from Peoplee", "unknown table Peoplee"),
    ("from people | select AGE, AGEE", "unknown column AGEE"),
    ("from people | where Agee = 1", "unknown column Agee"),
    ("from people | select Age | where NAME = 1", "unknown column NAME"),
])
def test_unknown_name_is_shown_as_the_query_writes_it(query, message):
    check_error(query, message)


@pytest.mark.parametrize("query", [
    "FROM people", "from people | Select age",
    "from people | WHERE age = 1", "TABLE t",
])
def test_words_of_the_language_are_small(query):
    check_error(query, "bad query")


GAPS = ("table t\nname, age, city\nAnn, 31, Rome\nCy, , Oslo\n\n"
        ",,\nBo, 25,\nend\n")
GAP_ROWS = ["Ann,31,Rome", "Cy,,Oslo", ",,", "Bo,25,"]


def gap_rows(stages):
    code, output = run(GAPS + f"from t{stages}\n")
    assert code == 0
    return output.split("\n")[1:-2]


def test_missing_values_print_as_nothing():
    assert gap_rows("") == GAP_ROWS


@pytest.mark.parametrize("sign", ["=", "!=", "<", "<=", ">", ">="])
@pytest.mark.parametrize("left, right", [
    ('""', "1"), ("1", '""'), ('""', '""'), ('""', '"a"'),
])
def test_comparison_with_missing_is_false(left, sign, right):
    assert gap_rows(f" | where {left} {sign} {right}") == []


@pytest.mark.parametrize("condition, rows", [
    ("age != 31", ["Bo,25,"]),
    ("age < 100", ["Ann,31,Rome", "Bo,25,"]),
    ('city > 0', ["Ann,31,Rome", "Cy,,Oslo"]),
    ("age = city", []),
    ("age is missing", ["Cy,,Oslo", ",,"]),
    ("AGE is not missing", ["Ann,31,Rome", "Bo,25,"]),
    ('"" is missing', GAP_ROWS),
    ('"" is not missing', []),
    ('" " is missing', []),
    ("0 is missing", []),
    ('"a" is not missing', GAP_ROWS),
])
def test_where_with_missing(condition, rows):
    assert gap_rows(f" | where {condition}") == rows


def test_one_column_missing_value_prints_as_empty_line():
    assert run(GAPS + "from t | select city") == (0, "city\nRome\nOslo\n\n\n\n")


@pytest.mark.parametrize("query", [
    "from people | where age is", "from people | where age missing",
    "from people | where age is not", "from people | where age not missing",
    "from people | where age is 1", "from people | where is missing",
    "from people | where age = missing", "from people | where age Is missing",
    "from people | where age is not not missing",
    "from people | where age is missing 1", "from people | select is",
    "from people | select not", "from missing", 'from people | select ""',
])
def test_missing_bad_query(query):
    check_error(query, "bad query")


def test_is_missing_unknown_column():
    check_error("from people | where Agee is missing", "unknown column Agee")


TOWNS = ("table t\nid, city, age\n1, Oslo, 31\n2, Rome, 25\n3, , 40\n"
         "4, Oslo, 4\n5, 9, \n6, Rome, 25.0\n7, oslo, 100\nend\n")


def sorted_ids(stages):
    code, output = run(TOWNS + f"from t | {stages} | select id\n")
    assert code == 0
    return "".join(output.split("\n")[1:-2])


@pytest.mark.parametrize("stages, ids", [
    ("sort age", "4261375"),
    ("sort age desc", "7312645"),
    ("sort city", "5142673"),
    ("sort city desc", "7261453"),
    ("sort city desc, age", "7264153"),
    ("sort city, age desc", "5142673"),
    ("sort city desc, age desc", "7261453"),
    ("sort AGE, age desc", "4261375"),
    ("sort age desc, city, Age", "7312645"),
    ("sort id desc | sort age", "4621375"),
    ("sort id desc | sort age desc", "7316245"),
    ("where age > 4 | sort age|sort city", "12673"),
])
def test_sort(stages, ids):
    assert sorted_ids(stages) == ids


def test_sort_keeps_columns():
    text = "table t\nB, a\n2.50, x\n-1, y\nend\nfrom t|sort b\n"
    assert run(text) == (0, "B,a\n-1,y\n2.5,x\n\n")


def test_sort_texts_by_character_code_after_numbers():
    text = "table t\nv\na\n10\nZ\n9\nab\nend\nfrom t | sort v\n"
    assert run(text) == (0, "v\n9\n10\nZ\na\nab\n\n")


def test_sort_table_without_rows():
    assert run("table t\na\nend\nfrom t | sort a\n") == (0, "a\n\n")


@pytest.mark.parametrize("query", [
    "from people | sort", "from people | sort age,",
    "from people | sort ,age", "from people | sort age name",
    "from people | sort desc", "from people | sort age desc desc",
    "from people | sort age, desc", "from people | sort age DESC",
    "from people | Sort age", "from people | sort 1",
    'from people | sort "age"', "from people | select sort",
    "from people | where desc = 1", "from people | select age desc",
])
def test_sort_bad_query(query):
    check_error(query, "bad query")


@pytest.mark.parametrize("query, column", [
    ("from people | sort age, x desc, y", "x"),
    ("from people | select age | sort Name", "Name"),
])
def test_sort_unknown_column(query, column):
    check_error(query, f"unknown column {column}")


@pytest.mark.parametrize("query, message", [
    ("from nobody | where x = 1 | order", "bad query"),
    ("from people | select x | where y = 1", "unknown column x"),
    ("from people | where age > 0 | sort x | select y", "unknown column x"),
    ("from people | where x = 1 | select y", "unknown column x"),
    ("from people | where age > 99 | sort age, x, y", "unknown column x"),
    ("from people | where age > 99 | select x, y", "unknown column x"),
])
def test_first_error_found_is_reported(query, message):
    check_error(query, message)


def test_failed_queries_leave_no_trace_but_the_exit_code():
    good = "from people | sort age | select name\n"
    failing = ["from people |", "from nobody",
               "from people | sort age | where x = 1"]
    text = PEOPLE + good + "".join(query + "\n" for query in failing) + good
    result = "name\nBo\nAnn\n\n"
    errors = ("error line 7: bad query\n\nerror line 8: unknown table nobody\n\n"
              "error line 9: unknown column x\n\n")
    assert run(text) == (1, result + errors + result)


@pytest.mark.parametrize("stage", ["sort b, a desc", "where b = a"])
def test_values_are_read_row_by_row_as_the_query_writes_them(stage, monkeypatch):
    seen = []

    def recording_reader(column, table):
        read = column_reader(column, table)

        def record(row):
            seen.append(values.shown_value(read(row)))
            return read(row)

        return record

    column_reader = values.Column.reader
    monkeypatch.setattr(values.Column, "reader", recording_reader)
    rows = [[values.cell_value(cell) for cell in row]
            for row in (["2", "1"], ["4", "3"])]
    table = Table(["a", "b"], rows)
    parse_query(f"from t | {stage}").run({"t": table})
    # A sort may read a value again later, so only first readings count.
    assert list(dict.fromkeys(seen)) == ["1", "2", "3", "4"]


@pytest.mark.parametrize("cell, shown", [
    ("3.50", "3.5"), ("1.005", "1.01"), ("-1.005", "-1.01"), ("007", "7"),
    ("12.00", "12"), ("-0.001", "0"), ("-0", "0"), ("-0.00", "0"),
    ("-0.005", "-0.01"), ("0.004999999999999999999999999999999", "0"),
    ("2.675", "2.68"), ("0.125", "0.13"), ("9.995", "10"), ("100", "100"),
    ("-007.10", "-7.1"), ("00.5", "0.5"), ("0.0000001", "0"),
    ("1.00499999999999999999999999999999999", "1"),
    ("123456789012345678901234567890123456789.995",
     "123456789012345678901234567890123456790"),
    ("1" + "0" * 5000, "1" + "0" * 5000),
    (".5", ".5"), ("5.", "5."), ("+1.000", "+1.000"), ("v 1.005", "v 1.005"),
])
def test_how_cells_are_shown(cell, shown):
    text = f"table t\nv\n{cell}\nend\nfrom t\n"
    assert run(text) == (0, f"v\n{shown}\n\n")


def test_rounding_is_only_for_showing():
    text = ("table t\nid, v\n1, 1.002\n2, 1.001\nend\n"
            "from t | where v = 1\n"
            "from t | where v > 1.001\n"
            "from t | sort v | where v != 1.002\n"
            "from t | sort v | select id\n")
    expected = "id,v\n\nid,v\n1,1\n\nid,v\n2,1\n\nid\n2\n1\n\n"
    assert run(text) == (0, expected)


CITIES = "table c\nname, city, Age\nAnn, Rome, 3.50\nBo, , 25\nend\n"


@pytest.mark.parametrize("stages, output", [
    ("rename city as town", "name,town,Age\nAnn,Rome,3.5\nBo,,25"),
    ("rename name as city, city as name",
     "city,name,Age\nAnn,Rome,3.5\nBo,,25"),
    ("rename name as city, city as age, age as name",
     "city,age,name\nAnn,Rome,3.5\nBo,,25"),
    ("rename AGE as Years, NAME as Who",
     "Who,city,Years\nAnn,Rome,3.5\nBo,,25"),
    ("rename age as AGE", "name,city,AGE\nAnn,Rome,3.5\nBo,,25"),
    ("rename name as n | where N = \"Bo\" | select n", "n\nBo"),
    ("rename age as n | sort n desc | select N", "n\n25\n3.5"),
])
def test_rename(stages, output):
    assert run(CITIES + f"from c | {stages}\n") == (0, output + "\n\n")


@pytest.mark.parametrize("query", [
    "from people | rename", "from people | rename age",
    "from people | rename age as", "from people | rename as x",
    "from people | rename age x", "from people | rename age As x",
    "from people | Rename age as x", "from people | rename age as x,",
    "from people | rename age as x name as y",
    "from people | rename age as 1", 'from people | rename age as "x"',
    "from people | rename age as as", "from people | rename age as rename",
    "from people | select rename", "from people | select as", "from as",
    "from people | rename age as x, AGE as y",
    "from people | rename age as x, age as x",
    "from nobody | rename z as x, z as y",
])
def test_rename_bad_query(query):
    check_error(query, "bad query")


@pytest.mark.parametrize("query, message", [
    ("from people | rename x as y", "unknown column x"),
    ("from people | rename age as name, X as y", "unknown column X"),
    ("from people | rename x as a, y as a", "unknown column x"),
    ("from people | rename age as x | select age", "unknown column age"),
    ("from people | rename age as NAME", "duplicate column NAME"),
    # The second of the two columns is shown, here the one not renamed.
    ("from people | rename name as AGE", "duplicate column age"),
    ("from people | rename age as x, name as X", "duplicate column x"),
    ("from people | rename age as Name | select q", "duplicate column Name"),
    ("from people | where q = 1 | rename age as name", "unknown column q"),
])
def test_rename_errors(query, message):
    check_error(query, message)


def test_leftmost_second_column_is_the_duplicate():
    text = "table t\na, b, c, d\nend\nfrom t | rename d as a, c as B\n"
    assert run(text) == (1, "error line 4: duplicate column B\n\n")


SALES = ("table sales\nitem, price, amount\nPen, 2, 3\nInk, 0.5, 0\n"
         "Pad, , 4\nend\n")  # lines 1-6


def test_let_example():
    query = "from sales | let total = (price + 2) * amount\n"
    expected = ("item,price,amount,total\nPen,2,3,12\nInk,0.5,0,0\n"
                "Pad,,4,\n\n")
    assert run(SALES + query) == (0, expected)


def calculated(calculation):
    text = f"table t\na, b\n7, 2\nend\nfrom t | let c = {calculation} | select c\n"
    code, output = run(text)
    assert code == 0
    return output.split("\n")[1]


@pytest.mark.parametrize("calculation, shown", [
    ("a", "7"), ("2 + 3 * 4", "14"), ("(2 + 3) * 4", "20"), ("2*3+4", "10"),
    ("10 - 4 - 3", "3"), ("24 / 4 / 2", "3"), ("8 / 4 * 2", "4"),
    ("10 - (4 - 3)", "9"), ("((a))", "7"), ("a -2", "5"), ("a-2", "5"),
    ("a - -2", "9"), ("a --2", "9"), ("a*-2", "-14"), ("(a) -2", "5"),
    ("7 -2 * 3", "1"), ("a -b", "5"), ("-2 - -2", "0"),
    ("(-2)", "-2"), ("a / b", "3.5"), ("1 / 3 * 3", "1"),
    ("2 / 3", "0.67"), ("-2 / 3", "-0.67"), ("1 / 8", "0.13"),
    ("0 - 1 / 1000", "0"),
    ("0.1 + 0.2", "0.3"),
    ("100000000000000000000000000000001 - 100000000000000000000000000000000",
     "1"),
    ('"" + 1', ""), ('"a" + ""', ""), ('"" * "a"', ""), ('"" / 0', ""),
    ('1 / ""', ""),
    ("a / 0", ""), ("a / 0.00", ""), ("a / -0", ""), ("0 / 0", ""),
    ("a / (b - b)", ""), ("a / (1 / 0)", ""), ("1 / 0 + 1", ""),
    ('1 / 0 & "x"', ""), ("length(a / 0)", ""), ('"" / "a"', ""),
    ('"a" / ""', ""), ("0 / a", "0"),
])
def test_calculation(calculation, shown):
    assert calculated(calculation) == shown


def test_long_and_deeply_nested_calculations():
    assert calculated("1" + " + 1" * 5000) == "5001"
    assert calculated("(" * 5000 + "1" + ")" * 5000) == "1"
    assert calculated("1 + (" * 3000 + "1" + ")" * 3000) == "3001"


def test_quotient_stays_exact_in_later_stages():
    query = ("from people | let x = age / 3 | where x * 3 = age"
             " | where x != 10.33 | select x\n")
    assert run(PEOPLE + query) == (0, "x\n10.33\n8.33\n\n")


def test_let_keeps_texts_as_texts():
    query = ('from people | let x = "3.50" | where x = "3.50" | select x\n'
             "from people | let n = name | sort n desc | select n\n")
    expected = "x\n3.50\n3.50\n\nn\nBo\nAnn\n\n"
    assert run(PEOPLE + query) == (0, expected)


@pytest.mark.parametrize("condition, rows", [
    ("age * 2 > 60", ["Ann,31"]),
    ("60 < age * 2", ["Ann,31"]),
    ("(age + 1) / 2 = 13", ["Bo,25"]),
    ("age -6 = 25", ["Ann,31"]),
    ('name + "" is missing', ["Ann,31", "Bo,25"]),
    ("age + 1 is not missing", ["Ann,31", "Bo,25"]),
])
def test_where_calculates(condition, rows):
    code, output = run(PEOPLE + f"from people | where {condition}\n")
    assert (code, output.split("\n")[1:-2]) == (0, rows)


@pytest.mark.parametrize("calculation", [
    "", "-age", "- 2", "-(2)", "--2", "+2", "1 +", "* 2", "1 2", "(1", "1)",
    "()", "(1))", "((1)", "1 (2)", "1 - - 2", "1 + - age", "age - -age",
    "1 ** 2", "1 % 2", "let", "1 = 1", "1,",
])
def test_calculation_bad_query(calculation):
    check_error(f"from people | let x = {calculation}", "bad query")


@pytest.mark.parametrize("query", [
    "from people | let", "from people | let x", "from people | let x 1",
    "from people | let = 1", "from people | let 1 = 1",
    "from people | let let = 1", "from people | Let x = 1",
    "from people | select let", "from let",
    "from people | where (age) is (missing)",
    "from people | where -age > 1",
])
def test_let_bad_query(query):
    check_error(query, "bad query")


@pytest.mark.parametrize("query, message", [
    ("from people | let x = name + 1", "not a number: Ann"),
    ("from people | let x = 1 + name", "not a number: Ann"),
    ('from people | let x = "l" * "r"', "not a number: l"),
    ('from people | let x = name / 0', "not a number: Ann"),
    ('from people | let x = 1 / "0"', "not a number: 0"),
    ('from people | let x = "9" -1', "not a number: 9"),
    ('from people | let x = "t" / 0', "not a number: t"),
    # Left side first, then right side, then the operation itself.
    ('from people | let x = 1 / 0 + ("a" + 1)', "not a number: a"),
    ('from people | let x = ("a" + 1) + ("b" + 1)', "not a number: a"),
    # Row by row, and in a condition from left to right.
    ("from people | let x = 1 / (age - 25) + name", "not a number: Ann"),
    ("from people | where age + \"a\" = name + 1", "not a number: a"),
    ("from people | where name + 1 is missing", "not a number: Ann"),
    ("from people | let x = q + r", "unknown column q"),
    ("from people | let age = q", "unknown column q"),
    ("from people | let AGE = name + 1", "duplicate column AGE"),
    ("from people | let x = x", "unknown column x"),
])
def test_calculation_errors(query, message):
    check_error(query, message)


def test_dividing_by_zero_gives_a_missing_value():
    text = ("table sales\nitem, price, amount\npen, 6, 3\ncap, 8, 0\nend\n"
            "from sales | let each = price / amount\n")
    expected = "item,price,amount,each\npen,6,3,2\ncap,8,0,\n\n"
    assert run(text) == (0, expected)


def test_quotient_by_zero_is_missing_in_conditions():
    query = "from people | where age / 0 is missing and not age / 0 != 1\n"
    assert run(PEOPLE + query) == (0, "name,age\nAnn,31\nBo,25\n\n")


def test_no_value_errors_without_rows():
    text = 'table t\na\nend\nfrom t | let b = a + 1 | where "x" + 1 = b\n'
    assert run(text) == (0, "a,b\n\n")


STAFF = ("table staff\nName, city, job, age\nAnn, Rome, dev, 31\n"
         "Bo, Oslo, dev, 25\nCy, Rome, dev, 40\nDi, , ops, \n"
         "Ed, Rome, ops, 3.50\nFy, , ops, \nend\n")  # lines 1-8


def grouped(stages):
    code, output = run(STAFF + f"from staff | {stages}\n")
    assert code == 0
    return output.split("\n")[:-2]


def test_group_example():
    stages = "group city, job: count() as n, average(age) as mean"
    assert grouped(stages) == [
        "city,job,n,mean", "Rome,dev,2,35.5", "Oslo,dev,1,25", ",ops,2,",
        "Rome,ops,1,3.5"]


def test_group_functions_leave_out_missing_values():
    stages = ("group job: sum(age) as s, min(age) as low, max(age) as high,"
              " count() as n")
    assert grouped(stages) == [
        "job,s,low,high,n", "dev,96,25,40,3", "ops,3.5,3.5,3.5,3"]


def test_group_without_any_value_is_missing():
    stages = ("where city is missing | group job: sum(age) as s,"
              " average(age) as a, min(city) as low, max(age) as high")
    assert grouped(stages) == ["job,s,a,low,high", "ops,,,,"]


def test_group_min_and_max_follow_the_order_of_values():
    text = ("table t\nk, v\n1, b\n1, 10\n1, Z\n1, \n1, 9\nend\n"
            "from t | group k: min(v) as low, max(v) as high\n")
    assert run(text) == (0, "k,low,high\n1,9,b\n\n")


def test_group_ignores_repeated_columns_and_capitals():
    stages = "group CITY, city, City: max(NAME) as Last"
    assert grouped(stages) == ["city,Last", "Rome,Ed", "Oslo,Bo", ",Fy"]


def test_group_tells_values_apart_by_value_and_kind():
    text = ("table t\nv\n3.50\n3.5\n1.001\n1.002\nend\n"
            'from t | group v: count() as n\n'
            'from t | let w = "3.5" | group w, v: count() as n'
            " | select n\n")
    expected = "v,n\n3.5,2\n1,1\n1,1\n\nn\n2\n1\n1\n\n"
    assert run(text) == (0, expected)


def test_group_results_are_exact_and_usable_later():
    stages = ("group job: average(age) as a | where a > 0"
              " | let t = a * 3 | select t")
    assert grouped(stages) == ["t", "96", "10.5"]
    stages = "group job: average(age) as a | where a * 2 = 7 | select job"
    assert grouped(stages) == ["job", "ops"]


def test_group_table_without_rows():
    text = "table t\na, b\nend\nfrom t | group a: sum(b) as s\n"
    assert run(text) == (0, "a,s\n\n")


@pytest.mark.parametrize("stage", [
    "group", "group age", "group age:", "group : count() as n",
    "group age count() as n", "group age, : count() as n",
    "group age: count()", "group age: count() as", "group age: count() n",
    "group age: count(age) as n", "group age: sum() as n",
    "group age: sum(1) as n", "group age: sum(age + 1) as n",
    "group age: sum age as n", "group age: median(age) as n",
    "group age: Count() as n", "group age: count() as n,",
    "group age: count() as count", "group age: count() as group",
    "group age: count() as sum", "group age: count() as average",
    "group age: count() as min", "group age: count() as max",
    "group age: count() as n name", "Group age: count() as n",
    "select count", "where max = 1",
])
def test_group_bad_query(stage):
    check_error(f"from people | {stage}", "bad query")


@pytest.mark.parametrize("stage, message", [
    ("group x: sum(y) as s", "unknown column x"),
    ("group age: sum(age) as age, max(y) as s", "unknown column y"),
    ("group age: count() as AGE", "duplicate column AGE"),
    ("group age: count() as n, sum(name) as N", "duplicate column N"),
    ("group age: sum(name) as s", "not a number: Ann"),
    ("group age: average(name) as s", "not a number: Ann"),
    ("group age: count() as n | select name", "unknown column name"),
])
def test_group_errors(stage, message):
    check_error(f"from people | {stage}", message)


@pytest.mark.parametrize("calculations, text", [
    # Row by row across the groups, then from left to right.
    ("sum(a) as x, sum(b) as y", "first"),
    ("sum(b) as y, sum(c) as z", "first"),
    ("sum(c) as z, sum(b) as y", "left"),
])
def test_group_reports_the_first_text(calculations, text):
    table = ("table t\nk, a, b, c\n1, 1, 1, 1\n2, 1, first, left\n"
             "1, second, 1, 1\nend\n")
    query = f"from t | group k: {calculations}\n"
    expected = f"error line 7: not a number: {text}\n\n"
    assert run(table + query) == (1, expected)


PLACES = ("table people\nname, city\nAnn, Oslo\nBo, Rome\nCy, \nDi, Bern\n"
         "Ed, oslo\nend\n"
         "table Towns\nLand, Town, size\nNorway, Oslo, 7\nItaly, Rome, 3\n"
         "Nowhere, , 1\nUSA, Rome, 2\nend\n")  # lines 1-15


def test_join_keeps_both_orders_and_drops_rows_without_partner():
    query = "from people | join towns on CITY = town\n"
    assert run(PLACES + query) == (0, "name,city,Land,size\nAnn,Oslo,Norway,7\n"
                                     "Bo,Rome,Italy,3\nBo,Rome,USA,2\n\n")


def test_join_chains_with_other_stages():
    query = ("from people | join TOWNS on city = Town | where size < 5 "
             "| rename name as who | select who, land\n")
    assert run(PLACES + query) == (0, "who,Land\nBo,Italy\nBo,USA\n\n")


def test_join_compares_as_where_does():
    text = ('table a\nx\n3.50\n7\nz\nend\ntable b\ny, n\n3.5, number\n'
            '7, seven\nend\nfrom a | let t = "7" | join b on t = y\n'
            'from a | join b on x = y\n')
    assert run(text) == (0, "x,t,n\n\nx,n\n3.5,number\n7,seven\n\n")


def test_join_without_rows_still_has_columns():
    query = "from people | where name = 1 | join towns on city = town\n"
    assert run(PLACES + query) == (0, "name,city,Land,size\n\n")


@pytest.mark.parametrize("stages, message", [
    ("join Nobody on x = y", "unknown table Nobody"),
    ("join towns on X = y", "unknown column X"),
    ("join towns on city = Y", "unknown column Y"),
    ("join towns on town = town", "unknown column town"),
    ("join towns on city = city", "unknown column city"),
    ("where name = 1 | join towns on city = y", "unknown column y"),
    ("rename name as SIZE | join towns on city = town",
     "duplicate column size"),
    ("join people on name = name", "duplicate column city"),
    ("join later on city = town", "unknown table later"),
    ("select x | join nobody on a = b", "unknown column x"),
])
def test_join_errors(stages, message):
    text = PLACES + f"from people | {stages}\ntable later\ntown\nend\n"
    assert run(text) == (1, f"error line 16: {message}\n\n")


@pytest.mark.parametrize("stage", [
    "join", "join towns", "join towns on", "join towns on city",
    "join towns on city =", "join towns city = town",
    "join towns on city != town", "join towns on 1 = town",
    'join towns on city = "Oslo"', "join towns On city = town",
    "join towns on city = town and", "join on on city = town",
    "join towns on on = town", "select join", "select on",
])
def test_join_bad_query(stage):
    check_error(f"from people | {stage}", "bad query")


AGES = ("table people\nname, age, city\nAnn, 31, Oslo\nBo, 25, Rome\n"
        "Cy, 40, \nDi, 52, Oslo\nEd, 19, Oslo\nFay, 33, \nGus, 61, \n"
        "end\n")  # lines 1-10


@pytest.mark.parametrize("stages, names", [
    ("first 2", "Ann Bo"),
    ("last 2", "Fay Gus"),
    ("first 0", ""),
    ("last 0", ""),
    ("first 0 by city", ""),
    ("last 0 by city", ""),
    ("first 007", "Ann Bo Cy Di Ed Fay Gus"),
    ("last 8", "Ann Bo Cy Di Ed Fay Gus"),
    ("first " + "9" * 5000, "Ann Bo Cy Di Ed Fay Gus"),
    ("last " + "9" * 5000, "Ann Bo Cy Di Ed Fay Gus"),
    ("first 1 by city", "Ann Bo Cy"),
    ("last 1 by CITY", "Bo Ed Gus"),
    ("first 2 by city", "Ann Bo Cy Di Fay"),
    ("last 2 by city", "Bo Di Ed Fay Gus"),
    ("first 1 by city, City", "Ann Bo Cy"),
    ("first 1 by city, name", "Ann Bo Cy Di Ed Fay Gus"),
    ("sort age desc | first 2 by city", "Gus Di Cy Ann Bo"),
])
def test_first_and_last(stages, names):
    query = f"from people | {stages} | select name\n"
    expected = "".join(f"{line}\n" for line in ["name", *names.split()])
    assert run(AGES + query) == (0, expected + "\n")


def test_first_keeps_all_columns():
    query = "from people | first 1 by city | where age > 30\n"
    expected = "name,age,city\nAnn,31,Oslo\nCy,40,\n\n"
    assert run(AGES + query) == (0, expected)


@pytest.mark.parametrize("stage", ["first", "last"])
def test_first_and_last_without_rows(stage):
    query = f"from t | {stage} 2 by a\n"
    assert run("table t\na\nend\n" + query) == (0, "a\n\n")


@pytest.mark.parametrize("stage, message", [
    ("first 1 by x", "unknown column x"),
    ("last 0 by age, x, y", "unknown column x"),
    ("where age > 99 | last 1 by x", "unknown column x"),
])
def test_first_and_last_unknown_column(stage, message):
    check_error(f"from people | {stage}", message)


@pytest.mark.parametrize("stage", [
    "first", "last", "first -1", "first 1.5", "last -0", "last 1.0",
    "first - 1", "first +1", "first n", 'first "1"', "first ٣", "first 1 2",
    "first 1 by", "first 1 by age,", "first 1 age", "first by age",
    "first 1 by 2", "first 1 by age name", "First 1", "first 1 By age",
    "select first", "select last", "select by",
])
def test_first_and_last_bad_query(stage):
    check_error(f"from people | {stage}", "bad query")


QUOTED = ('table t\nid, v\n1, "Oslo, ""old"" town"\n2,"  a "  \n3, "12"\n'
          '4, ""\n5, 5" pipe\n6,  "end" \n7, 12\n8, "Al ""Ace"" Dee"\n'
          '9, """"\n10, a "b" c\nend\n')  # lines 1-13


def ids(condition):
    code, output = run(QUOTED + f"from t | where {condition} | select id\n")
    assert code == 0
    return output.splitlines()[1:-1]


def test_cells_are_read_and_printed_with_quotes():
    expected = ('id,v\n1,"Oslo, ""old"" town"\n2,"  a "\n3,12\n4,\n'
                '5,"5"" pipe"\n6,end\n7,12\n8,"Al ""Ace"" Dee"\n9,""""\n'
                '10,"a ""b"" c"\n\n')
    assert run(QUOTED + "from t\n") == (0, expected)


@pytest.mark.parametrize("condition, found", [
    ('v = "Oslo, ""old"" town"', ["1"]),
    ('v = "  a "', ["2"]),
    ('v = "a"', []),
    ('v = "12"', ["3"]),
    ("v = 12", ["7"]),
    ("v is missing", ["4"]),
    ('v = "5"" pipe"', ["5"]),
    ('v = "Al ""Ace"" Dee"', ["8"]),
    ('v = """"', ["9"]),
])
def test_quoted_texts_compare_by_their_content(condition, found):
    assert ids(condition) == found


@pytest.mark.parametrize("text", ['"', '"""', '"a""', '"a" "b"', 'a""b'])
def test_unbalanced_quotes_in_query(text):
    check_error(f"from people | where name = {text}", "bad query")


def test_rows_of_one_column_and_quoted_empty_cells():
    text = 'table t\nv\n""\n","\n" "\n"end"\nend\nfrom t\n'
    assert run(text) == (0, 'v\n\n","\n" "\nend\n\n')


def test_empty_cells_around_quoted_ones():
    text = 'table t\na, b, c, d\n, "x,y" ,,\nend\nfrom t\n'
    assert run(text) == (0, 'a,b,c,d\n,"x,y",,\n\n')


def test_texts_from_queries_are_quoted_in_results():
    query = 'from people | first 1 | let x = " a,""b""" | select x\n'
    assert run(PEOPLE + query) == (0, 'x\n" a,""b"""\n\n')


def test_error_lines_add_no_quotes():
    check_error('from people | let x = " a,""b""" + 1',
                'not a number:  a,"b"')


@pytest.mark.parametrize("shown, printed", [
    ("a b", "a b"), ("a,b", '"a,b"'), ('a"', '"a"""'), (" a", '" a"'),
    ("a ", '"a "'), ("\ta", '"\ta"'), ("", ""),
])
def test_printed_field(shown, printed):
    assert values.printed_field(shown) == printed


def test_column_names_are_printed_by_the_same_rule():
    query = "from people | rename name as who | select who\n"
    assert run(PEOPLE + query) == (0, "who\nAnn\nBo\n\n")


LOGIC = "table t\nid, a, b\n1, 1, 2\n2, 1, 0\n3, 0, 2\n4, 0, 0\n5, , x\nend\n"


def logic_ids(condition):
    code, output = run(LOGIC + f"from t | where {condition} | select id\n")
    assert code == 0, output
    return "".join(output.split()[1:])


@pytest.mark.parametrize("condition, ids", [
    ("a = 1 and b = 2", "1"),
    ("a = 1 or b = 2", "123"),
    ("not a = 1", "345"),
    ("not a != 1", "125"),
    ("not not a = 1", "12"),
    ("not a = 1 and b = 2", "3"),
    ("not (a = 1 and b = 2)", "2345"),
    ("a = 1 or a = 0 and b = 2", "123"),
    ("(a = 1 or a = 0) and b = 2", "13"),
    ("a = 0 and b = 2 or a = 1", "123"),
    ("a = 1 and b = 2 or a = 0 and b = 0", "14"),
    ("a = 1 and b = 2 and id = 1", "1"),
    ("a = 1 or b = 2 or b = 0", "1234"),
    ("a is missing or a is not missing and b = 0", "245"),
    ("not a is missing", "1234"),
    ("((a = 1))", "12"),
    ("(a) = 1", "12"),
    ("((a + 1) * 2 = 4 or (b) is missing) and (id) > (0)", "12"),
    ("not (a + 1) * 2 = 4", "345"),
    ("(not (a = 1 or b = 2)) and not (id = 5)", "4"),
])
def test_combined_conditions(condition, ids):
    assert logic_ids(condition) == ids


def test_example_of_combined_conditions():
    text = ("table people\nname, age, city\nAnn, 31, Rome\nBo, 40, Oslo\n"
            "Cy, 50,\nDi, 20, Rome\nend\n"
            'from people | where age > 30 and not (city = "Oslo" or '
            "city is missing) | select name\n")
    assert run(text) == (0, "name\nAnn\n\n")


@pytest.mark.parametrize("condition", [
    "age > 0 or name + 1 = 1",
    "age < 0 and name + 1 = 1",
    "age > 0 or age > 0 and name + 1 = 1",
    "age < 0 and name + 1 = 1 and name + 1 = 1",
    "age < 0 and (name + 1 = 1 or name + 1 = 1)",
    "not (age > 0 or not name + 1 = 1) or age > 0",
])
def test_decided_condition_skips_the_right_side(condition):
    code, _ = run(PEOPLE + f"from people | where {condition}\n")
    assert code == 0


@pytest.mark.parametrize("condition, message", [
    ("age < 0 or name + 1 = 1", "not a number: Ann"),
    ("age > 0 and name + 1 = 1", "not a number: Ann"),
    ('name + 1 = 1 or "a" + 1 = 1', "not a number: Ann"),
    ("age < 0 and age > 0 or name + 1 = 1", "not a number: Ann"),
    ("age > 0 or x = 1", "unknown column x"),
    ("age < 0 and x is missing", "unknown column x"),
    ("x = 1 and y = 1", "unknown column x"),
])
def test_combined_condition_errors(condition, message):
    check_error(f"from people | where {condition}", message)


@pytest.mark.parametrize("condition", [
    "not", "not age", "age = 1 and", "or age = 1", "age = 1 and or age = 2",
    "age = 1 not age = 2", "age not = 1", "()", "(age = 1", "age = 1)",
    "(age = 1))", "((age = 1)", "(age) = 1)", "(age = 1) = 1",
    "(age = 1) is missing", "(age = 1) + 1 = 2", "age + (age = 1) = 2",
    "(age and age = 1)", "age = 1 And age = 2", "and = 1", "or is missing",
])
def test_combined_condition_bad_query(condition):
    check_error(f"from people | where {condition}", "bad query")


@pytest.mark.parametrize("condition", [
    " or ".join(["age = 0"] * 5000 + ["age = 31"]),
    " and ".join(["age = 31"] * 5000),
    "not " * 5000 + "age = 31",
    "(" * 5000 + "age = 31" + ")" * 5000,
    "not (" * 5000 + "(age) = 31" + ")" * 5000,
])
def test_long_and_deeply_nested_conditions(condition):
    query = f"from people | where {condition} | select name\n"
    assert run(PEOPLE + query) == (0, "name\nAnn\n\n")


def test_save_prints_nothing():
    assert run(PEOPLE + "from people | save adults\n") == (0, "")


def test_saved_table_can_be_used_like_any_other():
    text = PEOPLE + ("from people | where age >= 30 | save adults\n"
                     "from ADULTS | select name\n"
                     "from people | join adults on name = name | save both\n"
                     "from people | rename age as a | join adults on name = name\n")
    assert run(text) == (1, "name\nAnn\n\n"
                            "error line 8: duplicate column age\n\n"
                            "name,a,age\nAnn,31,31\n\n")


def test_saved_table_keeps_column_names_and_exact_values():
    text = PEOPLE + ("from people | let Third = age / 3 | save t\n"
                     "from t | let back = third * 3 | select Third, back\n")
    assert run(text) == (0, "Third,back\n10.33,31\n8.33,25\n\n")


def test_save_replaces_the_table_it_reads():
    text = PEOPLE + "from people | first 1 | save People\nfrom people\n"
    assert run(text) == (0, "name,age\nAnn,31\n\n")


def test_input_table_takes_the_place_of_one_above():
    text = PEOPLE + ("from people | save copy\n"
                     "table PEOPLE\ncity\nOslo\nend\n"
                     "from people\nfrom copy | select name\n"
                     "table copy\nx\n1\nend\n"
                     "from copy\n")
    assert run(text) == (0, "city\nOslo\n\nname\nAnn\nBo\n\nx\n1\n\n")


def test_failed_query_saves_nothing():
    text = PEOPLE + ("from people | let x = name + 1 | save people\n"
                     "from people | select q | save new\n"
                     "from people | select name\n"
                     "from new\n")
    assert run(text) == (1, "error line 6: not a number: Ann\n\n"
                            "error line 7: unknown column q\n\n"
                            "name\nAnn\nBo\n\n"
                            "error line 9: unknown table new\n\n")


@pytest.mark.parametrize("query", [
    "from people | save", "from people | save a | select name",
    "from people | save a |", "from people | save a b",
    "from people | save a, b", "from people | save save",
    "from people | save where", "from people | save 1",
    'from people | save "a"', "from nobody | save a | save b",
    "save a", "from save",
])
def test_save_bad_query(query):
    check_error(query, "bad query")


TEXTS = 'table t\nname, city, price, n\nAnn, Oslo, 3.50, 1\nBo, , 1.005, 2\nend\n'


def check_let(calculation, *shown):
    query = f"from t | let x = {calculation} | select x\n"
    printed = "".join(f"{value}\n" for value in shown)
    assert run(TEXTS + query) == (0, f"x\n{printed}\n")


@pytest.mark.parametrize("calculation, first, second", [
    ('name & " from " & city', "Ann from Oslo", ""),
    ('"No. " & n + 1', "No. 2", "No. 3"),
    ('n - 1 & n * 2', "02", "14"),
    ('n&n -1', "10", "21"),
    ('price & "x"', "3.5x", "1.01x"),
    ('price & ""', "", ""),  # "" is missing
    ('length(price)', "3", "4"),
    ('length(city)', "4", ""),
    ('length(name & city) + 1', "8", ""),
    ('upper(name & city)', "ANNOSLO", ""),
    ('lower(upper(name)) & upper(city)', "annOSLO", ""),
    ('upper("straße")', "STRASSE", "STRASSE"),
    ('length(upper("ß"))', "2", "2"),
    ('lower("ÄB")', "äb", "äb"),
    ('upper(price)', "3.5", "1.01"),
    ('((upper((name))))', "ANN", "BO"),
    ('length("a,b") * length(name) -1', "8", "5"),
    ('length(name) / 3 * 3', "3", "2"),
])
def test_texts(calculation, first, second):
    check_let(calculation, first, second)


@pytest.mark.parametrize("calculation", [
    "(1 & 2) + 1", "upper(12) + 1", "lower(12) * 1", "1 + (1 & 2)",
])
def test_outcome_on_texts_is_a_text(calculation):
    query = f"from t | let x = {calculation}\n"
    assert run(TEXTS + query) == (
        1, "error line 6: not a number: 12\n\n")


def test_missing_side_is_no_error_for_texts():
    check_let('(city & name) & "!"', "OsloAnn!", "")


def test_texts_bind_stronger_than_comparisons():
    query = ('from t | where name & n = "Bo" & 2 | select name\n'
             'from t | where not (upper(name) = "BO" or length(city) > 9)'
             ' | select name\n'
             'from t | where (lower(name)) & city is missing | select name\n')
    assert run(TEXTS + query) == (0, "name\nBo\n\nname\nAnn\n\nname\nBo\n\n")


def test_leftmost_unknown_column_in_texts():
    query = "from t | let x = upper(a & name) & b\n"
    assert run(TEXTS + query) == (1, "error line 6: unknown column a\n\n")


@pytest.mark.parametrize("calculation", [
    "upper", "upper name", "upper()", "upper(name", "upper(name))",
    "upper(name, city)", "upper(name = city)", "Upper(name)", "name &",
    "& name", "name && city", "upper + 1", "length",
])
def test_text_bad_query(calculation):
    check_error(f"from people | let x = {calculation}", "bad query")


@pytest.mark.parametrize("word", ["upper", "lower", "length"])
def test_function_names_are_reserved(word):
    check_error(f"from people | rename age as {word}", "bad query")


@pytest.mark.parametrize("opening", ["(", "upper(", "lower(("])
def test_deeply_nested_functions(opening):
    calculation = opening * 3000 + "name" + ")" * opening.count("(") * 3000
    query = f"from people | where upper({calculation}) = \"BO\" | select age\n"
    assert run(PEOPLE + query) == (0, "age\n25\n\n")


@pytest.mark.parametrize("stages", [
    "group name: count() as c | group c: average(c) as m | let x = m / 3",
    "let c = length(name) - 2 | group c: average(c) as m | let x = m / 3",
    "group name: count() as c | let x = c / 3",
])
def test_counts_and_lengths_stay_exact(stages):
    query = f"from people | {stages} | where x = 1 / 3 | first 1 | select x\n"
    assert run(PEOPLE + "table people\nname\nAnn\nend\n" + query) == (
        0, "x\n0.33\n\n")


def settings(*pairs):
    return [argument for pair in pairs for argument in ("--set", pair)]


def test_given_values_in_where():
    query = "from people | where age > $limit and name = $who | select name\n"
    assert run(PEOPLE + query, *settings("limit=30", "who=Ann")) == (
        0, "name\nAnn\n\n")


@pytest.mark.parametrize("written, shown", [
    ("007", "7"), ("-1.005", "-1.01"), ("a=b", "a=b"), (" 7", '" 7"'),
    ('"7"', '"""7"""'), ("1e3", "1e3"), ("+1", "+1"), ("", ""), ("$x", "$x"),
])
def test_given_value_is_number_or_text_as_given(written, shown):
    query = "from people | first 1 | let x = $v | select x\n"
    assert run(PEOPLE + query, *settings(f"v={written}")) == (
        0, f"x\n{shown}\n\n")


def test_given_numbers_and_texts_work_as_values():
    query = ('from people | first 1 | let x = age -$n | let y = upper($t & $n)'
             ' | select x, y\n')
    assert run(PEOPLE + query, *settings("n=1", "t=a")) == (
        0, "x,y\n30,A1\n\n")


def test_empty_given_value_is_missing():
    query = "from people | where $e is missing and not name != $e | select age\n"
    assert run(PEOPLE + query, *settings("e=")) == (0, "age\n31\n25\n\n")


def test_later_value_counts_and_capitals_make_no_difference():
    query = "from people | where age = $AGE | select name\n"
    assert run(PEOPLE + query, *settings("Age=31", "age=25")) == (
        0, "name\nBo\n\n")


def test_words_of_the_language_name_values():
    query = "from people | where name = $from | select name\n"
    assert run(PEOPLE + query, *settings("from=Bo")) == (0, "name\nBo\n\n")


def test_dollar_in_quoted_text_is_no_value():
    query = 'from people | first 1 | let x = "$a" | select x\n'
    assert run(PEOPLE + query) == (0, "x\n$a\n\n")


@pytest.mark.parametrize("stages, message", [
    ("where age > $Limit", "unknown value Limit"),
    ("where $a = x", "unknown value a"),
    ("where x = $a", "unknown column x"),
    ("where age > 0 or age > $a", "unknown value a"),
    ("where name + 1 > 0 and age > $a", "unknown value a"),
    ("let name = $a", "unknown value a"),
    ("where age > 99 | where age > $a", "unknown value a"),
])
def test_unknown_value_is_an_error_about_a_name(stages, message):
    check_error(f"from people | {stages}", message)


@pytest.mark.parametrize("stages", [
    "where age > $ a", "where age > $", "where age > $1", "where age > -$a",
    "select $a", "sort $a", "let $a = 1", "first $a", "save $a",
    "group $a: count() as n", "group age: sum($a) as n",
    "where age > $a | select",
])
def test_dollar_in_a_wrong_place(stages):
    check_error(f"from people | {stages}", "bad query")


@pytest.mark.parametrize("arguments", [
    ["--set"], ["a=1"], ["--set", "a"], ["--set=a=1"], ["--get", "a=1"],
    ["--set", "=1"], ["--set", "1a=1"], ["--set", "a b=1"], ["--set", "$a=1"],
    ["--set", " a=1"], ["--set", "a=1", "more"],
])
def test_bad_arguments(arguments):
    assert run(PEOPLE + "from people\n", *arguments) == (
        2, "error: bad arguments\n")


QUARTERS = ("table sales\nshop, quarter, amount\nb, Q2, 1\na, Q1, 2\n"
         "b, Q2, 3\nb, Q1,\nc,, x\nend\n")  # lines 1-8


def check_pivot(stages, *lines):
    expected = "".join(f"{line}\n" for line in lines)
    assert run(QUARTERS + f"from sales | {stages}\n") == (0, expected + "\n")


@pytest.mark.parametrize("calculation, rows", [
    ("sum(amount)", ["b,,4", "a,2,"]),
    ("average(amount)", ["b,,2", "a,2,"]),
    ("min(amount)", ["b,,1", "a,2,"]),
    ("max(AMOUNT)", ["b,,3", "a,2,"]),
])
def test_pivot(calculation, rows):
    check_pivot(f"pivot Quarter: {calculation}", "shop,Q1,Q2", *rows)


def test_pivot_count_is_missing_without_rows():
    check_pivot("select shop, quarter | pivot quarter: count()",
                "shop,Q1,Q2", "b,1,2", "a,1,")


def test_pivot_missing_is_a_value_in_the_columns_that_stay():
    text = "table t\nk, v\n, a\n1, a\n, a\nend\nfrom t | pivot v: count()\n"
    assert run(text) == (0, "k,a\n,2\n1,1\n\n")


def test_pivot_without_columns_that_stay():
    check_pivot("select quarter | pivot quarter: count()", "Q1,Q2", "2,2")
    check_pivot("select quarter, amount | pivot quarter: max(quarter)",
                "amount,Q1,Q2", "1,,Q2", "2,Q1,", "3,,Q2", ",Q1,")
    check_pivot("where shop = \"z\" | select quarter | pivot quarter: count()",
                "")


def test_pivot_without_rows_keeps_only_the_columns_that_stay():
    check_pivot('where shop = "z" | pivot quarter: sum(amount)', "shop")


def test_pivot_names_and_orders_columns_by_value():
    text = ('table t\nv\nb\n10\n"x, y"\n9.500\n"B2"\nend\n'
            "from t | pivot v: count()\n")
    assert run(text) == (0, '9.5,10,B2,b,"x, y"\n1,1,1,1,1\n\n')


@pytest.mark.parametrize("cells, name", [
    (["a", "A"], "a"), (["1.002", "1.001"], "1"), (['"1"', "1"], "1"),
    (["K"], "K"),
])
def test_pivot_duplicate_column_comes_before_errors_in_values(cells, name):
    rows = "".join(f"0, {cell}, x\n" for cell in cells)
    text = f"table t\nk, v, n\n{rows}end\nfrom t | pivot v: sum(n)\n"
    line = len(cells) + 4
    assert run(text) == (1, f"error line {line}: duplicate column {name}\n\n")


@pytest.mark.parametrize("stages, message", [
    ("pivot x: sum(y)", "unknown column x"),
    ("pivot shop: sum(y)", "unknown column y"),
    ("pivot amount: sum(shop)", "not a number: b"),
    ("pivot shop: sum(quarter)", "not a number: Q2"),
    ("pivot quarter: sum(amount) as s", "bad query"),
    ("pivot quarter, shop: count()", "bad query"),
    ("pivot quarter: count(), count()", "bad query"),
    ("pivot quarter: count(amount)", "bad query"),
    ("pivot quarter", "bad query"),
    ("select pivot", "bad query"),
])
def test_pivot_errors(stages, message):
    assert run(QUARTERS + f"from sales | {stages}\n") == (
        1, f"error line 9: {message}\n\n")


def test_pivot_ignores_values_in_dropped_rows():
    check_pivot("pivot quarter: sum(amount) | select shop", "shop", "b", "a")


MONTHS = ("table january\na, b\n1, 2\nend\n"
          "table february\nb, c\n3, 4\nend\n")  # lines 1-8


def check_append(query, *lines):
    expected = "".join(f"{line}\n" for line in lines) + "\n"
    assert run(MONTHS + query + "\n") == (0, expected)


def test_append_example():
    check_append("from january | append february", "a,b,c", "1,2,", ",3,4")


def test_append_keeps_the_order_of_the_columns_so_far():
    check_append("from february | append january", "b,c,a", "3,4,", "2,,1")


def test_append_matches_names_whatever_their_capitals():
    query = "from january | rename b as B | append FEBRUARY"
    check_append(query, "a,B,c", "1,2,", ",3,4")


def test_append_itself_keeps_equal_rows():
    check_append("from january | append january | append january",
                 "a,b", "1,2", "1,2", "1,2")


def test_append_rows_so_far_and_later_stages():
    check_append("from january | where a = 9 | append february", "a,b,c",
                 ",3,4")
    check_append("from january | append february | sort a | where c is missing",
                 "a,b,c", "1,2,")


def test_append_table_without_rows_adds_its_columns():
    text = MONTHS + "table t\nd, a\nend\nfrom january | append t\n"
    assert run(text) == (0, "a,b,d\n1,2,\n\n")


def test_append_saved_table_changes_neither_table():
    text = (MONTHS + "from january | append february | save both\n"
            "from both\nfrom january\nfrom february\n")
    assert run(text) == (0, "a,b,c\n1,2,\n,3,4\n\na,b\n1,2\n\nb,c\n3,4\n\n")


@pytest.mark.parametrize("stages, message", [
    ("append March", "unknown table March"),
    ("select x | append march", "unknown column x"),
    ("append march | select x", "unknown table march"),
    ("append", "bad query"),
    ("append february, january", "bad query"),
    ("append append", "bad query"),
    ("select append", "bad query"),
])
def test_append_errors(stages, message):
    assert run(MONTHS + f"from january | {stages}\n") == (
        1, f"error line 9: {message}\n\n")
