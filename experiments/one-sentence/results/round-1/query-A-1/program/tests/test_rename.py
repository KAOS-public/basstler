"""The `rename` stage, and columns that would share a name."""
import pytest

from test_main import assert_answer, assert_error, run

TWINS = "table t\nv, w, V, W\n1, 2, 3, 4\nend\n"


@pytest.mark.parametrize(
    "stages, lines",
    [
        ("rename name as who", ["who,age", "Ann,31", "Bo,25"]),
        ("rename NAME as Who, age as years", ["Who,years", "Ann,31", "Bo,25"]),
        ("rename name as age, age as name", ["age,name", "Ann,31", "Bo,25"]),
        ("rename name as NAME", ["NAME,age", "Ann,31", "Bo,25"]),
        ("rename age as n, name as age", ["age,n", "Ann,31", "Bo,25"]),
        ("rename name as who | select WHO", ["who", "Ann", "Bo"]),
        (
            "rename age as as | where as > 30 | rename as as rename",
            ["name,rename", "Ann,31"],
        ),
    ],
)
def test_renamings(stages, lines):
    assert_answer(f"from people | {stages}", *lines)


def test_table_itself_is_not_changed():
    text = "table t\na\n1\nend\nfrom t | rename a as b\nfrom t\n"
    assert run(text) == (0, "b\n1\n\na\n1\n\n")


@pytest.mark.parametrize(
    "stage",
    [
        "rename",
        "rename name",
        "rename name as",
        "rename name who",
        "rename name AS who",
        "rename name as who,",
        "rename name as who age as years",
        "rename name as 1",
        'rename name as "who"',
        "rename name as select",
        "rename name as a, name as b",
        "rename name as a, NAME as a",
        "rename x as a, x as b",
    ],
)
def test_bad_rename(stage):
    assert_error(f"from people | {stage}", "bad query")


@pytest.mark.parametrize(
    "stages, message",
    [
        ("rename x as a, y as b", "unknown column x"),
        ("rename name as age, y as b", "unknown column y"),
        ("rename name as age", "duplicate column age"),
        ("rename name as Age", "duplicate column age"),
        ("rename age as NAME", "duplicate column NAME"),
        ("rename name as a, age as A", "duplicate column A"),
        ("rename name as age | select x", "duplicate column age"),
        ("select x | rename name as age", "unknown column x"),
        ("rename name as age | sort", "bad query"),
    ],
)
def test_rename_errors(stages, message):
    assert_error(f"from people | {stages}", message)


@pytest.mark.parametrize(
    "stages, message",
    [
        ("where v = 1", "duplicate column V"),
        ("where v = 9", "duplicate column V"),
        ("sort w", "duplicate column V"),
        ("rename v as a", "duplicate column W"),
        ("where x = 1", "unknown column x"),
        ("sort x", "unknown column x"),
        ("rename x as a", "unknown column x"),
    ],
)
def test_no_stage_passes_on_shared_names(stages, message):
    assert run(TWINS + f"from t | {stages}\n") == (1, f"error line 5: {message}\n\n")


def test_stages_may_remove_shared_names():
    text = "table t\nv, w, V\n1, 2, 3\nend\n"
    queries = "from t | select w, v\nfrom t | rename v as a\n"
    assert run(text + queries) == (0, "w,v\n2,1\n\na,w,V\n1,2,3\n\n")
