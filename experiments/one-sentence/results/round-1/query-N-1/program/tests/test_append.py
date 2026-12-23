import pytest
from test_main import run

TABLES = """table january
day, amount
2, 5
1, 7
end
table february
Note, AMOUNT, Day
x, 3.50, 4
, "8", 3
end
table ab
a,b
1,2
end
table bc
b,c
3,4
end
table empty
z, day
end
"""

# The number of the first line behind the tables.
LINE = TABLES.count("\n") + 1


def ask(*queries):
    return run(TABLES + "".join(query + "\n" for query in queries))


@pytest.mark.parametrize(
    "query, out",
    [
        ("from ab | append bc", "a,b,c\n1,2,\n,3,4\n"),
        ("from bc | append ab", "b,c,a\n3,4,\n2,,1\n"),
        # By name, whatever the place and the case; the old spelling stays.
        (
            "from january | append FEBRUARY",
            "day,amount,Note\n2,5,\n1,7,\n4,3.5,x\n3,8,\n",
        ),
        ("from ab | append ab", "a,b\n1,2\n1,2\n"),
        ("from january | append empty", "day,amount,z\n2,5,\n1,7,\n"),
        ("from empty | append january", "z,day,amount\n,2,5\n,1,7\n"),
        ("from empty | append empty", "z,day\n"),
        (
            "from january | append february | sort day",
            "day,amount,Note\n1,7,\n2,5,\n3,8,\n4,3.5,x\n",
        ),
        ("from ab | append bc | where a is missing", "a,b,c\n,3,4\n"),
        ("from ab | append bc | group b: sum(a) as s", "b,s\n2,1\n3,\n"),
        # A quoted cell stays a text.
        (
            'from january | append february | where amount = "8"',
            "day,amount,Note\n3,8,\n",
        ),
    ],
)
def test_append(query, out):
    assert ask(query) == (out + "\n", 0)


def test_worked_out_numbers_stay_exact():
    queries = (
        "from ab | let third = a / 3 | select third | save t",
        "from ab | select a | rename a as n | append t"
        " | where third is missing or third * 3 = 1",
    )
    assert ask(*queries) == ("n,third\n1,\n,0.33\n\n", 0)


def test_the_appended_tables_are_not_changed():
    queries = ("from ab | append bc | save all", "from ab", "from bc")
    assert ask(*queries) == ("a,b\n1,2\n\nb,c\n3,4\n\n", 0)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from ab | append March", "unknown table March"),
        ("from ab | select x | append march", "unknown column x"),
        ("from ab | append march | select x", "unknown table march"),
        ("from ab | append", "bad query"),
        ("from ab | append 1", "bad query"),
        ("from ab | append bc ab", "bad query"),
        ("from ab | append bc, ab", "bad query"),
        ("from ab | select append", "bad query"),
    ],
)
def test_append_errors(query, message):
    assert ask(query) == (f"error line {LINE}: {message}\n\n", 1)
