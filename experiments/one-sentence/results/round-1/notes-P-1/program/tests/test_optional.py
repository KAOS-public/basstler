"""Optional ingredients, marked with "?", and "buy --all"."""

import pytest
from test_main import run

from recipes import Ingredient, RecipeError, parse


@pytest.mark.parametrize(
    "line, ingredient",
    [
        ("- pepper?", Ingredient("pepper", optional=True)),
        ("- pepper \t ? \t", Ingredient("pepper", optional=True)),
        ("-pepper?", Ingredient("pepper", optional=True)),
        ("- parsley: 5 g ?", Ingredient("parsley", 5, "g", True)),
        ("- egg: 2?", Ingredient("egg", 2, optional=True)),
        ("- pepper??", Ingredient("pepper?", optional=True)),
        ("- pepper ? ?", Ingredient("pepper ?", optional=True)),
        ("- why?: 2", Ingredient("why?", 2)),
    ],
)
def test_read(line, ingredient):
    assert parse(f"# A\n{line}")[0].ingredients == [ingredient]


@pytest.mark.parametrize(
    "line, message",
    [
        ("- ?", "missing name"),
        ("- : 1 ?", "missing name"),
        ("- egg: ?", "bad amount"),
        ("- egg:?", "bad amount"),
        ("- egg: 1 ??", "bad amount"),
        ("-", "missing text"),
    ],
)
def test_bad_line(line, message):
    with pytest.raises(RecipeError, match=f"^line 2: {message}$"):
        parse(f"# A\n{line}")


def test_titles_and_steps_keep_the_question_mark():
    result = run("show", text=b"# Tea?\n> More?\n")
    assert result.stdout == b"# Tea?\n> More?\n"


TEXT = (
    b"# A\nserves: 1\n- Parsley: 5 g?\n- pepper??\n- egg: 1\n"
    b"# B\n- parsley: 1 g\n- EGG: 2 ?\n- salt ?\n- Salt\n"
)


@pytest.mark.parametrize(
    "arguments, output",
    [
        (
            ("show", "--only", "A"),
            b"# A\nserves: 1\n- Parsley: 5 g ?\n- pepper? ?\n- egg: 1\n",
        ),
        (
            ("scale", "2", "--only", "A"),
            b"# A\nserves: 2\n- Parsley: 10 g ?\n- pepper? ?\n- egg: 2\n",
        ),
        (("names",), b"egg\nParsley\npepper?\nsalt\n"),
        (("buy",), b"egg: 1\nparsley: 1 g\nSalt\n"),
        (("buy", "--all"), b"egg: 3\nParsley: 6 g\npepper?\nsalt\n"),
        (("--only", "A", "buy", "--all"), b"egg: 1\nParsley: 5 g\npepper?\n"),
        (("buy", "--only", "A"), b"egg: 1\n"),
    ],
)
def test_commands(arguments, output):
    result = run(*arguments, text=TEXT)
    assert (result.stdout, result.returncode) == (output, 0)


@pytest.mark.parametrize(
    "arguments, output",
    [(("buy",), b"x: 900 g\n"), (("buy", "--all"), b"x: 1.1 kg\n")],
)
def test_only_counted_amounts_choose_the_unit(arguments, output):
    result = run(*arguments, text=b"# A\n- x: 900 g\n- x: 0.2 kg ?\n")
    assert result.stdout == output


def test_nothing_to_buy():
    result = run("buy", text=b"# A\n- salt?\n")
    assert (result.stdout, result.returncode) == (b"nothing\n", 0)


def test_json():
    result = run("json", text=b"# A\n- x: 1 g ?\n- y?\n- z\n")
    assert result.stdout == (
        b'[{"title":"A","ingredients":[{"name":"x","amount":1,"unit":"g",'
        b'"optional":true},{"name":"y","optional":true},{"name":"z"}],'
        b'"steps":[]}]\n'
    )


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("buy", "all"), b"bad argument"),
        (("buy", ""), b"bad argument"),
        (("buy", "--all "), b"bad argument"),
        (("buy", "--all", "--all"), b"too many arguments"),
        (("buy", "x", "y"), b"too many arguments"),
        (("names", "--all"), b"too many arguments"),
    ],
)
def test_wrong_call(arguments, message):
    result = run(*arguments, text=b"water\n")
    assert (result.stdout, result.returncode) == (b"", 2)
    assert result.stderr == b"usage: " + message + b"\n"
