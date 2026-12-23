import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).parent.parent / "main.py"


def run(text, *arguments):
    done = subprocess.run(
        [sys.executable, MAIN, *arguments],
        input=text,
        capture_output=True,
        text=True,
    )
    return done.returncode, done.stdout, done.stderr


def output(text, *arguments):
    code, out, err = run(text, *arguments)
    assert (code, err) == (0, "")
    return out.splitlines()


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- parsley: 5 g ?", "- parsley: 5 g ?"),
        ("- pepper?", "- pepper ?"),
        ("-pepper \t ?  ", "- pepper ?"),
        ("- pepper??", "- pepper? ?"),
        ("- pepper ? ?", "- pepper ? ?"),
        ("- why? not", "- why? not"),
    ],
)
def test_show(line, shown):
    assert output(f"# A\n{line}\n", "show") == ["# A", shown]


@pytest.mark.parametrize(
    "line, message",
    [
        ("- ?", "missing name"),
        ("- : 1 ?", "missing name"),
        ("- egg: ?", "bad amount"),
        ("- egg: 2 ??", "bad amount"),
        ("-", "missing text"),
    ],
)
def test_wrong_line(line, message):
    assert run(f"# A\n{line}\n", "check") == (1, f"line 2: {message}\n", "")


def test_scale_keeps_the_mark():
    text = "# A\nserves: 1\n- egg: 1 ?\n- salt?\n"
    assert output(text, "scale", "2") == [
        "# A",
        "serves: 2",
        "- egg: 2 ?",
        "- salt ?",
    ]


def test_json():
    assert output("# A\n- egg: 1 ?\n- salt\n", "json") == [
        '[{"title":"A","ingredients":['
        '{"name":"egg","amount":1,"optional":true},{"name":"salt"}],"steps":[]}]'
    ]


TEXT = "# A\n- Egg: 1 ?\n- salt?\n- egg: 2\n"


def test_names_lists_optional_ingredients():
    assert output(TEXT, "names") == ["Egg", "salt"]


def test_buy_leaves_optional_ingredients_out():
    assert output(TEXT, "buy") == ["egg: 2"]


def test_buy_all():
    assert output(TEXT, "buy", "--all") == ["Egg: 3", "salt"]


def test_buy_all_with_only():
    text = TEXT + "# B\n- oil\n"
    assert output(text, "buy", "--only", "b", "--all") == ["oil"]


def test_buy_nothing():
    assert output("# A\n- salt?\n", "buy") == ["nothing"]


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["all"], "bad argument"),
        ([""], "bad argument"),
        (["--all "], "bad argument"),
        (["--all", "--all"], "too many arguments"),
        (["x", "y"], "too many arguments"),
    ],
)
def test_buy_usage(arguments, message):
    assert run("", "buy", *arguments) == (2, "", f"usage: {message}\n")
