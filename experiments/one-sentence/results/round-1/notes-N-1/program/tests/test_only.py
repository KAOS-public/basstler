import pytest

from test_main import run

TEXT = (
    "# Pea  Soup\n- water: 1 l\n- Salt\n"
    "# Cake\nserves: 2\ntime: 45 min\n- salt: 2 g\n- egg: 3\n> Bake.\n"
)


def assert_answers(arguments, output, exit_code=0, text=TEXT):
    result = run(text, *arguments)
    assert result.stdout.decode("utf-8") == output
    assert result.stderr == b""
    assert result.returncode == exit_code


@pytest.mark.parametrize(
    "arguments, output",
    [
        (("check",), "ok\n"),
        (("titles",), "Cake\n"),
        (("show",), "# Cake\nserves: 2\ntime: 45 min\n- salt: 2 g\n- egg: 3\n> Bake.\n"),
        (
            ("scale", "4"),
            "# Cake\nserves: 4\ntime: 45 min\n- salt: 4 g\n- egg: 6\n> Bake.\n",
        ),
        (("names",), "egg\nsalt\n"),
        (("buy",), "egg: 3\nsalt: 2 g\n"),
        (("time",), "Cake: 45 min\ntotal: 45 min\n"),
        (
            ("json",),
            '[{"title":"Cake","serves":2,"time":45,"ingredients":'
            '[{"name":"salt","amount":2,"unit":"g"},{"name":"egg","amount":3}],'
            '"steps":["Bake."]}]\n',
        ),
    ],
)
def test_every_command(arguments, output):
    assert_answers((*arguments, "--only", "Cake"), output)


@pytest.mark.parametrize(
    "arguments",
    [
        ("--only", "pea soup", "buy"),
        ("buy", "--only", " PEA \t Soup "),
    ],
)
def test_place_of_option_and_spelling_of_title(arguments):
    assert_answers(arguments, "Salt\nwater: 1 l\n")


def test_option_between_command_and_argument():
    assert_answers(
        ("scale", "--only", "Cake", "2"),
        "# Cake\nserves: 2\ntime: 45 min\n- salt: 2 g\n- egg: 3\n> Bake.\n",
    )


def test_empty_result():
    assert_answers(("time", "--only", "Pea Soup"), "nothing\n")


@pytest.mark.parametrize("title", ["--only", "check", "-x"])
def test_argument_after_option_is_always_the_title(title):
    assert_answers(
        ("titles", "--only", title), f"{title}\n", text=f"# {title}\n# B"
    )


@pytest.mark.parametrize("command", [("check",), ("scale", "2"), ("time",)])
@pytest.mark.parametrize("text", [TEXT, "", "# A"])
def test_no_such_recipe(command, text):
    assert_answers(
        (*command, "--only", " No  Such "),
        "cannot: no recipe No Such\n",
        exit_code=3,
        text=text,
    )


def test_other_cannot_errors():
    assert_answers(
        ("scale", "2", "--only", "pea soup"),
        "cannot: no serves in Pea Soup\n",
        exit_code=3,
    )


@pytest.mark.parametrize("title", ["A", "Missing"])
def test_wrong_lines_of_other_recipes_are_reported(title):
    assert_answers(
        ("check", "--only", title),
        "line 3: unknown line\n",
        exit_code=1,
        text="# A\n# B\nbad",
    )


@pytest.mark.parametrize(
    "arguments, message",
    [
        (("--only",), "missing title"),
        (("check", "--only"), "missing title"),
        (("check", "--only", ""), "missing title"),
        (("bake", "--only", " \t "), "missing title"),
        (("--only", "A", "--only"), "missing title"),
        (("--only", "A", "--only", " "), "missing title"),
        (("--only", "", "--only", "A"), "missing title"),
        (("--only", "A", "--only", "A"), "--only given twice"),
        (("bake", "--only", "A", "x", "--only", "B"), "--only given twice"),
        (("--only", "A"), "missing command"),
        (("--only", "check", "bake"), "unknown command bake"),
        (("check", "x", "--only", "A"), "too many arguments"),
        (("scale", "--only", "2"), "missing argument"),
        (("scale", "0", "--only", "A"), "bad servings"),
    ],
)
def test_wrong_call(arguments, message):
    assert_answers(arguments, f"usage: {message}\n", exit_code=2, text="bad")
