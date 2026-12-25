import pytest
from test_main import COMMANDS, assert_output, run_main

TEXT = (
    "# Soup\nserves: 2\ntime: 10 min\n- water: 1 l\n- salt\n> Boil.\n"
    "# Olive Bread\ntime: 1 h\n- flour: 500 g\n- salt: 2 g\n"
)


def run_call(arguments, text=TEXT):
    result = run_main(arguments, text.encode())
    return result.returncode, result.stdout.decode(), result.stderr.decode()


@pytest.mark.parametrize(
    "command, output",
    [
        ("check", "ok\n"),
        ("titles", "Soup\n"),
        ("show", "# Soup\nserves: 2\ntime: 10 min\n- water: 1 l\n- salt\n> Boil.\n"),
        ("names", "salt\nwater\n"),
        ("buy", "salt\nwater: 1 l\n"),
        ("scale 4", "# Soup\nserves: 4\ntime: 10 min\n- water: 2 l\n- salt\n> Boil.\n"),
        ("time", "Soup: 10 min\ntotal: 10 min\n"),
        (
            "json",
            '[{"title":"Soup","serves":2,"time":10,"ingredients":'
            '[{"name":"water","amount":1,"unit":"l"},{"name":"salt"}],'
            '"steps":["Boil."]}]\n',
        ),
    ],
)
def test_each_command_answers_for_one_recipe(command, output):
    assert_output(f"{command} --only Soup", TEXT, output)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--only", "Soup", "scale", "4"],
        ["scale", "--only", "Soup", "4"],
        ["scale", "4", "--only", "Soup"],
    ],
)
def test_option_stands_anywhere(arguments):
    assert run_call(arguments) == run_call(["scale", "4", "--only", "Soup"])
    assert run_call(arguments)[0] == 0


def test_title_is_compared_as_a_name():
    output = "flour: 500 g\nsalt: 2 g\n"
    assert run_call(["buy", "--only", " olive \t BREAD "]) == (0, output, "")


@pytest.mark.parametrize("title", ["--only", "check", "-x"])
def test_argument_after_the_option_is_always_the_title(title):
    result = run_call(["--only", title, "titles"], f"# {title}\n# Soup\n")
    assert result == (0, f"{title}\n", "")


def test_nothing_about_the_selected_recipe():
    assert_output("names --only Tea", "# Soup\n- salt\n# Tea\n", "nothing\n")


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("text", ["", TEXT])
def test_no_recipe_with_the_title(command, text):
    result = run_call([*command.split(), "--only", " Green \t tea "], text)
    assert result == (3, "cannot: no recipe Green tea\n", "")


@pytest.mark.parametrize("command", COMMANDS)
def test_wrong_lines_of_other_recipes_are_reported(command):
    arguments = [*command.split(), "--only", "Soup"]
    result = run_call(arguments, "# Soup\nserves: 1\n# Bread\nbad\n")
    assert result == (1, "line 4: unknown line\n", "")


def test_wrong_text_goes_before_no_recipe():
    result = run_call(["check", "--only", "Tea"], "bad")
    assert result == (1, "line 1: unknown line\n", "")


def test_other_recipes_cause_no_cannot():
    assert run_call(["scale", "2", "--only", "Soup"])[0] == 0


def test_selected_recipe_can_cause_cannot():
    result = run_call(["scale", "2", "--only", "olive bread"])
    assert result == (3, "cannot: no serves in Olive Bread\n", "")


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--only"], "missing title"),
        (["buy", "--only"], "missing title"),
        (["buy", "--only", ""], "missing title"),
        (["bake", "--only", " \t "], "missing title"),
        (["--only", "a", "--only"], "missing title"),
        (["--only", "", "--only", "a"], "missing title"),
        (["--only", "a", "--only", ""], "missing title"),
        (["--only", "a", "--only", "a"], "--only given twice"),
        (["bake", "--only", "a", "x", "--only", "b"], "--only given twice"),
        (["--only", "Soup"], "missing command"),
        (["--only", "--only"], "missing command"),
        (["--only", "Tea", "bake"], "unknown command bake"),
        (["--only", "Tea", "buy", "x"], "bad argument"),
        (["scale", "--only", "2"], "missing argument"),
        (["scale", "--only", "Tea", "x"], "bad servings"),
    ],
)
def test_wrong_call(arguments, message):
    assert run_call(arguments, "bad") == (2, "", f"usage: {message}\n")
