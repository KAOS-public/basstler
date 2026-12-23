import pytest

from test_main import run

TEXT = (
    "# Soup\nserves: 2\n- Parsley: 5 g ?\n- water: 1 l\n- pepper?\n"
    "# Stew\n- parsley: 2 g\n- water: 1 l\t \t?\n"
)


def assert_answers(arguments, output, exit_code=0, text=TEXT):
    result = run(text, *arguments)
    assert result.stdout.decode("utf-8") == output
    assert result.returncode == exit_code


@pytest.mark.parametrize(
    "arguments, output",
    [
        # Left out lines do not count for the spelling either.
        (("buy",), "parsley: 2 g\nwater: 1 l\n"),
        (("buy", "--all"), "Parsley: 7 g\npepper\nwater: 2 l\n"),
        (("buy", "--only", "Soup"), "water: 1 l\n"),
        (("--only", "Soup", "buy", "--all"), "Parsley: 5 g\npepper\nwater: 1 l\n"),
        (("names",), "Parsley\npepper\nwater\n"),
        (
            ("show", "--only", "Soup"),
            "# Soup\nserves: 2\n- Parsley: 5 g ?\n- water: 1 l\n- pepper ?\n",
        ),
        (
            ("scale", "4", "--only", "Soup"),
            "# Soup\nserves: 4\n- Parsley: 10 g ?\n- water: 2 l\n- pepper ?\n",
        ),
        (
            ("json", "--only", "Soup"),
            '[{"title":"Soup","serves":2,"ingredients":['
            '{"name":"Parsley","amount":5,"unit":"g","optional":true},'
            '{"name":"water","amount":1,"unit":"l"},'
            '{"name":"pepper","optional":true}],"steps":[]}]\n',
        ),
    ],
)
def test_commands(arguments, output):
    assert_answers(arguments, output)


def test_buy_with_only_optional_ingredients_has_nothing():
    assert_answers(("buy",), "nothing\n", text="# A\n- salt ?")


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- pepper??", "- pepper? ?"),
        ("- pepper ? ?", "- pepper ? ?"),
        ("- egg: 3?", "- egg: 3 ?"),
        ("- why?: 2", "- why?: 2"),
    ],
)
def test_one_mark_is_taken_away(line, shown):
    assert_answers(("show",), f"# A\n{shown}\n", text=f"# A\n{line}")


@pytest.mark.parametrize(
    "line, message",
    [
        ("- ?", "missing name"),
        ("- : 2 ?", "missing name"),
        ("- egg: ?", "bad amount"),
        ("- egg: 3??", "bad amount"),
    ],
)
def test_wrong_lines(line, message):
    assert_answers(("check",), f"line 2: {message}\n", 1, text=f"# A\n{line}")


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("buy", "all"), "bad argument"),
        (("buy", "--ALL"), "bad argument"),
        (("buy", ""), "bad argument"),
        (("buy", "--all", "--all"), "too many arguments"),
        (("buy", "x", "y"), "too many arguments"),
        (("names", "--all"), "too many arguments"),
    ],
)
def test_wrong_call(arguments, message):
    assert_answers(arguments, f"usage: {message}\n", 2, text="bad")
