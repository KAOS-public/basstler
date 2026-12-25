import pytest
from test_main import assert_output, run_main


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- parsley: 5 g ?", "- parsley: 5 g ?"),
        ("- pepper?", "- pepper ?"),
        ("-pepper \t ? \t ", "- pepper ?"),
        ("- egg: 1 1/2?", "- egg: 1.5 ?"),
        ("- pepper??", "- pepper? ?"),
        ("- pepper ? ?", "- pepper ? ?"),
        ("- why? not", "- why? not"),
        ("- why?: 2", "- why?: 2"),
    ],
)
def test_show_marks_optional_ingredients(line, shown):
    assert_output("show", f"# Soup\n{line}\n", f"# Soup\n{shown}\n")


@pytest.mark.parametrize(
    "line, message",
    [
        ("- ?", "missing name"),
        ("- : 3 ?", "missing name"),
        ("- egg: ?", "bad amount"),
        ("- egg: 1 ??", "bad amount"),
    ],
)
def test_wrong_optional_ingredient(line, message):
    assert_output("check", f"# Soup\n{line}\n", f"line 2: {message}\n", 1)


def test_question_marks_of_titles_and_steps_stay():
    text = "# Soup?\n> Done?\n"
    assert_output("show", text, text)


def test_scale_keeps_the_mark():
    text = "# Soup\nserves: 1\n- egg: 1 ?\n- salt?\n"
    output = "# Soup\nserves: 2\n- egg: 2 ?\n- salt ?\n"
    assert_output("scale 2", text, output)


def test_json_has_optional_as_last_key():
    text = "# A\n- egg: 1 g ?\n- salt?\n- water\n"
    output = (
        '[{"title":"A","ingredients":['
        '{"name":"egg","amount":1,"unit":"g","optional":true},'
        '{"name":"salt","optional":true},{"name":"water"}],"steps":[]}]\n'
    )
    assert_output("json", text, output)


def test_names_lists_optional_ingredients():
    assert_output("names", "# A\n- salt?\n- egg\n", "egg\nsalt\n")


MIXED = "# A\n- SALT: 1 g ?\n- Egg?\n# B\n- salt: 2 g\n- egg: 1 ?\n"


@pytest.mark.parametrize(
    "command, output",
    [
        ("buy", "salt: 2 g\n"),
        ("buy --all", "Egg: 1\nSALT: 3 g\n"),
        ("--only A buy --all", "Egg\nSALT: 1 g\n"),
        ("buy --only A", "nothing\n"),
    ],
)
def test_buy_counts_optional_ingredients_only_with_all(command, output):
    assert_output(command, MIXED, output)


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["buy", "x"], "bad argument"),
        (["buy", ""], "bad argument"),
        (["buy", "--ALL"], "bad argument"),
        (["buy", "--all", "--all"], "too many arguments"),
        (["buy", "x", "y"], "too many arguments"),
        (["show", "--all"], "too many arguments"),
    ],
)
def test_wrong_buy_call(arguments, message):
    result = run_main(arguments, b"bad")
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr.decode() == f"usage: {message}\n"
