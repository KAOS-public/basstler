import pytest

from test_main import call


def run(arguments, text):
    return call(arguments, text.encode())


BREAD = "# Bread\nserves: 2\n- flour: 500 g\n- salt\n> Mix {flour} and {salt}.\n"


@pytest.mark.parametrize(
    "arguments, step",
    [
        (["show"], "> Mix 500 g flour and salt."),
        (["scale", "4"], "> Mix 1000 g flour and salt."),
    ],
)
def test_show_and_scale_fill_the_steps(arguments, step):
    output, code = run(arguments, BREAD)
    assert (output.decode().splitlines()[-1], code) == (step, 0)


def test_json_fills_the_steps():
    output, code = run(["json"], BREAD)
    assert b'"steps":["Mix 500 g flour and salt."]' in output
    assert code == 0


@pytest.mark.parametrize(
    "ingredients, step, printed",
    [
        ("- Olive  Oil: 1/3 l ?", "{ olive \t oil }", "0.33 l Olive Oil"),
        ("- egg: 2\n- Egg: 5 g", "{EGG}", "2 egg"),
        ("- pepper?", "{pepper}{pepper}.", "pepperpepper."),
        ("- pepper??", "{pepper?}", "pepper?"),
        ("- a {b: 1", "{a {b}}", "1 a {b}"),
        ("- a", "} {a} } {", "} a } {"),
        ("- a", "{ {x", "{ {x"),
        ("- x: 0.001", "{x}", "0.01 x"),
    ],
)
def test_braces(ingredients, step, printed):
    output, code = run(["show"], f"# A\n> {step}\n{ingredients}\n")
    assert (output.decode().splitlines()[-1], code) == (f"> {printed}", 0)


def test_used_recipe_is_named_and_scaled():
    text = "# P\nserves: 1\n- @ dough: 2\n> Roll {Dough}.\n# Dough\nserves: 4\n"
    output, code = run(["scale", "3", "--only", "P"], text)
    assert output.endswith(b"> Roll 6 dough.\n")
    assert code == 0


@pytest.mark.parametrize(
    "step", ["{}", "{ }", "{salt}", "{@Dough}", "{flour}", "{egg} {salt}"]
)
def test_unknown_ingredient(step):
    # flour is only inside the used recipe.
    text = f"# P\n- egg\n- @Dough: 1\n> {step}\n# Dough\nserves: 1\n- flour\n"
    assert run(["check"], text) == (b"line 4: unknown ingredient\n", 1)


@pytest.mark.parametrize(
    "line, others, message",
    [
        ("- egg: 0", "", "bad amount"),
        ("- @egg: 1", "", "unknown recipe"),
        ("- @egg: 1", "# egg\n", "no serves"),
        ("- @egg: 1", "# egg\nserves: 1\n- @A: 1\n", "circular recipe"),
    ],
)
def test_wrong_ingredient_lines_do_not_count(line, others, message):
    text = f"# A\nserves: 1\n> {{egg}}\n{line}\n{others}"
    output, code = run(["check"], text)
    assert output.decode().splitlines()[:2] == [
        "line 3: unknown ingredient",
        f"line 4: {message}",
    ]
    assert code == 1


def test_a_right_line_counts_beside_a_wrong_one():
    text = "# A\n- @B: 1\n- B: 3\n> {b}\n"
    assert run(["check"], text) == (b"line 2: unknown recipe\n", 1)


def test_wrong_step_is_reported_like_other_lines():
    text = "# A\n> {x}\nserves: 1\n# A\n- y\n> {y}\n"
    output = b"line 2: unknown ingredient\nline 3: too late\nline 4: duplicate title\n"
    assert run(["check"], text) == (output, 1)
    assert run(["titles"], text) == (b"line 2: unknown ingredient\n", 1)
