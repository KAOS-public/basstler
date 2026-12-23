"""The stages `first` and `last`."""

import pytest

from test_main import run

PEOPLE = """table people
name, city, job, age
Ann, Oslo, cook, 31
Bo, Rome, cook, 25
Cy, , cook, 40
Di, Oslo, smith, 52
Ed, , cook, 20
Fay, oslo, cook, 33
Gus, Oslo, cook, 18
end
"""

# The number of the first line behind the table.
LINE = PEOPLE.count("\n") + 1


def ask(query):
    return run(PEOPLE + query + "\n")


def names(query):
    out, code = ask(query + " | select name")
    assert code == 0
    return out.split()[1:]


@pytest.mark.parametrize(
    "stage, kept",
    [
        ("first 2", ["Ann", "Bo"]),
        ("last 2", ["Fay", "Gus"]),
        ("first 0", []),
        ("last 0", []),
        ("first 007", ["Ann", "Bo", "Cy", "Di", "Ed", "Fay", "Gus"]),
        ("last 100", ["Ann", "Bo", "Cy", "Di", "Ed", "Fay", "Gus"]),
        ("first 1 by city", ["Ann", "Bo", "Cy", "Fay"]),
        ("last 1 by city", ["Bo", "Ed", "Fay", "Gus"]),
        ("first 2 by city", ["Ann", "Bo", "Cy", "Di", "Ed", "Fay"]),
        ("last 2 by city", ["Bo", "Cy", "Di", "Ed", "Fay", "Gus"]),
        ("first 0 by city", []),
        ("last 0 by city", []),
        ("first 1 by city, job", ["Ann", "Bo", "Cy", "Di", "Fay"]),
        ("first 1 by CITY, city", ["Ann", "Bo", "Cy", "Fay"]),
    ],
)
def test_rows_kept(stage, kept):
    assert names(f"from people | {stage}") == kept


def test_example_keeps_the_order_of_the_rows_and_all_columns():
    out = (
        "name,city,job,age\nDi,Oslo,smith,52\nCy,,cook,40\nFay,oslo,cook,33\n"
        "Ann,Oslo,cook,31\nBo,Rome,cook,25\nEd,,cook,20\n\n"
    )
    assert ask("from people | sort age desc | first 2 by city") == (out, 0)


def test_values_are_the_same_as_for_group():
    text = 'table t\nid, v\n1, 3.5\n2, 3.50\nend\nfrom t | first 1 by v\n'
    assert run(text) == ("id,v\n1,3.5\n\n", 0)
    query = 'from t | let w = "3.5" | first 1 by w'
    assert run(text.replace("from t | first 1 by v", query))[0].count("\n") == 3


@pytest.mark.parametrize("word", ["first", "last"])
def test_very_long_count(word):
    assert len(names(f"from people | {word} {'9' * 5000}")) == 7


@pytest.mark.parametrize("word", ["first", "last"])
@pytest.mark.parametrize(
    "rest",
    [
        "",
        "-1",
        "-0",
        "1.5",
        "1.0",
        "1.",
        "+1",
        "\u0661",
        '"1"',
        "age",
        "1 + 1",
        "1 2",
        "1 by",
        "1 by city,",
        "1 by city job",
        "1 by 2",
        "1, 2",
        "by city",
    ],
)
def test_bad_query(word, rest):
    out = f"error line {LINE}: bad query\n\n"
    assert ask(f"from people | {word} {rest}") == (out, 1)


@pytest.mark.parametrize("word", ["first", "last", "by"])
def test_new_words_are_not_names(word):
    out = f"error line {LINE}: bad query\n\n"
    assert ask(f"from people | rename age as {word}") == (out, 1)


@pytest.mark.parametrize("word", ["first", "last"])
def test_leftmost_unknown_column_also_without_rows(word):
    query = f"from people | {word} 0 | {word} 0 by city, Town, size"
    out = f"error line {LINE}: unknown column Town\n\n"
    assert ask(query) == (out, 1)
