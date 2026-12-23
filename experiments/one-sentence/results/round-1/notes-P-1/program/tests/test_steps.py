"""Ingredients named in braces inside the steps."""

import pytest
from test_all_errors import wrong_lines
from test_main import run

from recipes import RecipeError, parse
from steps import printed_steps

BREAD = b"# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}.\n"


@pytest.mark.parametrize(
    "arguments, step",
    [
        (("show",), b"> Mix 500 g flour and salt."),
        (("scale", "4"), b"> Mix 1000 g flour and salt."),
        (("scale", "3", "--only", "bread"), b"> Mix 750 g flour and salt."),
    ],
)
def test_printed(arguments, step):
    result = run(*arguments, text=BREAD)
    assert (result.stdout.splitlines()[-1], result.returncode) == (step, 0)


def test_json():
    result = run("json", text=BREAD)
    assert b'"steps":["Mix 500 g flour and salt."]' in result.stdout


@pytest.mark.parametrize(
    "lines, step, printed",
    [
        ("- egg: 2", "{egg}", "2 egg"),
        ("- egg: 1 1/3", "{egg}{egg}", "1.33 egg1.33 egg"),
        ("- Olive \t Oil :  2   l ?", "{ olive  OIL }", "2 l Olive Oil"),
        ("- salt ?", "{salt}", "salt"),
        ("- pepper??", "{pepper?}", "pepper?"),
        ("- x: 1\n- X: 2 g", "{X}", "1 x"),
        ("- a{b", "{a{b}}", "a{b}"),
        ("- x", "} {x} } {", "} x } {"),
        ("- x", "{x} {y", "x {y"),
        ("- x", "{ } {", None),
    ],
)
def test_braces(lines, step, printed):
    text = f"# A\n> {step}\n{lines}"
    if printed is None:
        with pytest.raises(RecipeError, match="^line 2: unknown ingredient$"):
            parse(text)
    else:
        assert printed_steps(parse(text)[0]) == [printed]


def test_many_open_braces():
    step = "{" * 1_000_000
    assert printed_steps(parse(f"# A\n> {step}")[0]) == [step]


def test_used_recipe():
    text = (
        b"# Pizza\nserves: 1\n- @dough: 2\n> Roll {Dough}.\n"
        b"# Dough\nserves: 1\n- flour\n"
    )
    result = run("show", "--only", "Pizza", text=text)
    assert result.stdout.endswith(b"- @dough: 2\n> Roll 2 dough.\n")


@pytest.mark.parametrize(
    "text, lines",
    [
        ("# A\n> {}", ["2: unknown ingredient"]),
        ("# A\n> {x} {y}\n- x", ["2: unknown ingredient"]),
        ("# A\n- x\n# B\n> {x}", ["4: unknown ingredient"]),
        ("# A\n- x?\n> {x?}", ["3: unknown ingredient"]),
        ("# A\n- x: 0\n> {x}", ["2: bad amount", "3: unknown ingredient"]),
        (
            "# A\n> {B}\n- @B: 1\n# B\nserves: 1\n- x\n> {x}\n# C\n- @B: 1\n> {x}",
            ["10: unknown ingredient"],
        ),
        (
            "# A\n- @B: 1\n> {@B}\n# B\nserves: 1",
            ["3: unknown ingredient"],
        ),
        ("# A\n> {B}\n- @B: 1", ["2: unknown ingredient", "3: unknown recipe"]),
        ("# A\n- @B: 1\n> {B}\n# B", ["2: no serves", "3: unknown ingredient"]),
        (
            "# A\nserves: 1\n- @A: 1\n> {A}",
            ["3: circular recipe", "4: unknown ingredient"],
        ),
        ("# A\nserves: 1\n- @A: 1\n- A\n> {A}", ["3: circular recipe"]),
        # Also below a wrong title line.
        ("#\n> {x}", ["1: missing text", "2: unknown ingredient"]),
        (
            "# A\n- x\n# a\n> {x}",
            ["3: duplicate title", "4: unknown ingredient"],
        ),
        (
            "> {x}\n# A\n> {x}\nserves: 1",
            ["1: no recipe yet", "3: unknown ingredient", "4: too late"],
        ),
    ],
)
def test_wrong_lines(text, lines):
    assert wrong_lines(text) == [f"line {line}" for line in lines]
