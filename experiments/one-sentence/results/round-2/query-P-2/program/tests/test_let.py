import pytest

from test_main import run

SALES = "table sales\nname, price, amount\nAnn, 3, 2\nBo, 1.5, 4\nend\n"


def table(columns, *rows):
    return "".join(f"{line}\n" for line in ["table t", columns, *rows, "end"])


def printed(*lines):
    return "".join(f"{line}\n" for line in lines) + "\n", 0


def failed(message, text):
    return f"error line {text.count(chr(10)) + 1}: {message}\n\n", 1


def calculated(calculation):
    """Returns what a calculation on the row a = 6, b = 2, m missing shows."""
    text = table("a, b, m", "6, 2,")
    out, code = run(f"{text}from t | let x = {calculation} | select x\n")
    assert code == 0, out
    return out.split("\n")[1]


def test_example():
    query = "from sales | let total = (price + 2) * amount\n"
    assert run(SALES + query) == printed(
        "name,price,amount,total", "Ann,3,2,10", "Bo,1.5,4,14"
    )


@pytest.mark.parametrize(
    "calculation, expected",
    [
        ("a", "6"),
        ("7", "7"),
        ("-7.5", "-7.5"),
        ("a + b * 3", "12"),
        ("a * b + 3", "15"),
        ("a - b - 1", "3"),
        ("a / b / 3", "1"),
        ("a / b * 3", "9"),
        ("a - b + 1", "5"),
        ("(a + b) * 3", "24"),
        ("a - (b - 1)", "5"),
        ("((a))", "6"),
        ("((a + 1) * (b + 1)) / 7", "3"),
        ("a -2", "4"),
        ("a-2", "4"),
        ("2-1", "1"),
        ("(a)-2", "4"),
        ("a -2 * 3", "0"),
        ("a - -2", "8"),
        ("a--2", "8"),
        ("a * -2", "-12"),
        ("-2 - -2", "0"),
        ("(-2)", "-2"),
        ("a -2.5", "3.5"),
        ("a+b", "8"),
        ("1 / 3", "0.33"),
        ("1 / 3 * 3", "1"),
        ("2 / 3", "0.67"),
        ("0 - 1 / 200", "-0.01"),
        ("0 - 1 / 201", "0"),
        ("m + 1", ""),
        ("1 - m", ""),
        ("m / b", ""),
        ("a / m", ""),
        ('"" * 2', ""),
        ("100000000000000000000000000000 + 1", "100000000000000000000000000001"),
    ],
)
def test_calculations(calculation, expected):
    assert calculated(calculation) == expected


def test_very_long_and_deep_calculations():
    assert calculated("1" + " + 1" * 5000) == "5001"
    assert calculated("(" * 5000 + "1" + ")" * 5000) == "1"
    assert calculated("1 - (" * 3000 + "1" + ")" * 3000) == "1"
    nines = "9" * 6000
    assert calculated(f"{nines} + 1") == "1" + "0" * 6000


def test_later_stages_use_the_exact_value():
    stages = "let c = 1 / 3 | where c * 3 = 1 | where c != 0.33 | let d = c * 6"
    text = table("a", "1")
    assert run(f"{text}from t | {stages}\n") == printed("a,c,d", "1,0.33,2")


def test_computed_numbers_sort_as_numbers():
    text = table("a, n", "2, w", ", x", "10, y", "1, z")
    query = "from t | let b = a * 1 | sort b desc | select b\n"
    assert run(text + query) == printed("b", "10", "2", "1", "")


def test_a_text_stays_a_text():
    text = table("a", "x")
    query = 'from t | let b = "007" | let c = a | where b != 7\n'
    assert run(text + query) == printed("a,b,c", "x,007,x")
    query = 'from t | let b = "7" | let c = b + 1\n'
    assert run(text + query) == failed("not a number: 7", text)


@pytest.mark.parametrize(
    "condition, names",
    [
        ("price * 2 > 5", ["Ann"]),
        ("5 < price * 2", ["Ann"]),
        ("(price + 1) * 2 = amount + 1", ["Bo"]),
        ("price -1 = 2", ["Ann"]),
        ("price * amount is not missing", ["Ann", "Bo"]),
        ("(price) is missing", []),
    ],
)
def test_where_takes_calculations(condition, names):
    out, code = run(f"{SALES}from sales | where {condition} | select name\n")
    assert (out, code) == printed("name", *names)


@pytest.mark.parametrize(
    "stage, message",
    [
        ("let x = name + 1", "not a number: Ann"),
        ("let x = 1 + name", "not a number: Ann"),
        ('let x = name + "b"', "not a number: Ann"),
        ('let x = m + "b"', "not a number: b"),
        ('let x = "b" / 0', "not a number: b"),
        ('let x = 1 / 0 + "b"', "not a number: b"),
        ('let x = "b" + 1 / 0', "not a number: b"),
        ('let x = ("b" + 1) + 1 / 0', "not a number: b"),
        ('let x = m + ("c" * 1)', "not a number: c"),
        ("where name * 2 > 1", "not a number: Ann"),
        ("let x = name + y", "unknown column y"),
        ("let x = y + z", "unknown column y"),
        ("let x = x + 1", "unknown column x"),
        ("where name + 1 > y", "unknown column y"),
        ("let A = 1", "duplicate column A"),
        ("let a = y", "unknown column y"),
    ],
)
def test_errors(stage, message):
    text = table("name, a, b, m", "Ann, 6, 2,")
    assert run(f"{text}from t | {stage}\n") == failed(message, text)


def test_no_rows_means_no_errors_of_values():
    text = table("a")
    query = 'from t | let b = "x" + 1\n'
    assert run(text + query) == printed("a,b")


@pytest.mark.parametrize(
    "stage",
    [
        "let",
        "let x",
        "let x =",
        "let = 1",
        "let 1 = 1",
        "let from = 1",
        "let x 1",
        "let x == 1",
        "let x = -price",
        "let x = - 2",
        "let x = -(2)",
        "let x = +2",
        "let x = a - - 2",
        "let x = a - -b",
        "let x = a +",
        "let x = * a",
        "let x = a b",
        "let x = a 2",
        "let x = 2 -a -",
        "let x = ()",
        "let x = (a",
        "let x = a)",
        "let x = (a))",
        "let x = )a(",
        "let x = a (b)",
        "let x = a ** 2",
        "let x = a = 1",
        "where a > -a",
        "sort a + 1",
        "select a + 1",
    ],
)
def test_bad_query(stage):
    assert run(f"{SALES}from sales | {stage}\n") == failed("bad query", SALES)


def test_let_is_still_a_name():
    text = table("let", "1")
    query = "from t | let x = let + 1\n"
    assert run(text + query) == printed("let,x", "1,2")
