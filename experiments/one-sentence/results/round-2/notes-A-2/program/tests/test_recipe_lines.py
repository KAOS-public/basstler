"""A recipe inside a recipe: ingredient lines like "- @Dough: 2"."""

import pytest
from test_all_errors import assert_wrong_lines
from test_main import COMMANDS, assert_output

DOUGH = "# Dough\nserves: 4\n- flour: 1 kg\n- water: 600 ml\n- salt\n"
PIZZA = "# Pizza\nserves: 2\n- @Dough: 2\n- tomato: 3\n"


@pytest.mark.parametrize("text", [PIZZA + DOUGH, DOUGH + PIZZA])
def test_recipe_stands_above_or_below(text):
    assert_output("check", text, "ok\n")


@pytest.mark.parametrize(
    "written, printed",
    [
        ("- @Dough: 2", "- @Dough: 2"),
        ("-@ \t dough :1 1/2", "- @dough: 1.5"),
        ("- @Dough: 0.5?", "- @Dough: 0.5 ?"),
    ],
)
def test_show(written, printed):
    text = f"# A\n{written}\n# Dough\nserves: 1\n"
    assert_output("show --only A", text, f"# A\n{printed}\n")


@pytest.mark.parametrize(
    "wrong_line, message",
    [
        ("- @", "missing name"),
        ("- @ ?", "missing name"),
        ("- @: 2", "missing name"),
        ("- @Dough", "bad amount"),
        ("- @Dough:", "bad amount"),
        ("- @Dough: 0", "bad amount"),
        ("- @Dough: 2 g", "bad amount"),
        ("- @Tea", "bad amount"),
        ("- @Tea: 1", "unknown recipe"),
    ],
)
def test_wrong_recipe_line(wrong_line, message):
    assert_wrong_lines(f"# A\n{wrong_line}\n{DOUGH}", f"line 2: {message}")


@pytest.mark.parametrize(
    "information, errors",
    [
        ("", []),
        ("time: 1 h\n", []),
        ("serves: x\n", ["line 4: bad value"]),
        ("- egg\nserves: 2\n", ["line 5: too late"]),
    ],
)
def test_recipe_without_good_serves(information, errors):
    text = f"# A\n- @B: 1\n# B\n{information}"
    assert_wrong_lines(text, "line 2: no serves", *errors)


def test_wrong_title_cannot_be_referred_to():
    text = "# A\n- @B: 1\n#\nserves: 1\n- @C: 1\n"
    assert_wrong_lines(
        text,
        "line 2: unknown recipe",
        "line 3: missing text",
        "line 5: unknown recipe",
    )


def test_errors_are_in_text_order_and_only_check_shows_all():
    text = "# A\n- @B: 1\nbad\n"
    assert_wrong_lines(text, "line 2: unknown recipe", "line 3: unknown line")
    assert_output("titles", text, "line 2: unknown recipe\n", 1)


@pytest.mark.parametrize("command", COMMANDS)
def test_every_command_rejects_a_circle(command):
    text = "# A\nserves: 1\n- @a: 1\n"
    assert_output(command, text, "line 3: circular recipe\n", 1)


def test_every_line_on_a_circle_is_wrong():
    text = (
        "# A\nserves: 1\n- @B: 1\n- @D: 1\n"
        "# B\nserves: 1\n- @C: 1\n"
        "# C\nserves: 1\n- @A: 1\n- @B: 1\n"
        "# D\nserves: 1\n"
        "# E\nserves: 1\n- @A: 1\n"
    )
    lines = (3, 7, 10, 11)
    assert_wrong_lines(text, *(f"line {n}: circular recipe" for n in lines))


@pytest.mark.parametrize(
    "text, only_error",
    [
        ("# A\n- @B: 1\n# B\nserves: 1\n- @A: 1\n", "line 5: no serves"),
        ("# A\nserves: 1\n- @B: 1 g\n# B\nserves: 1\n- @A: 1\n", "line 3: bad amount"),
    ],
)
def test_wrong_line_closes_no_circle(text, only_error):
    assert_wrong_lines(text, only_error)


def test_two_ways_to_a_recipe_are_no_circle():
    text = "# A\n- @B: 1\n- @C: 1\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n"
    assert_output("check", text, "ok\n")


def test_scale_changes_only_the_line():
    output = "# Pizza\nserves: 3\n- @Dough: 3\n- tomato: 4.5\n"
    assert_output("scale 3 --only Pizza", PIZZA + DOUGH, output)


def test_json():
    text = "# A\n- @ b: 2\n- @B: 0.5 ?\n# B\nserves: 1\n"
    expected = (
        '[{"title":"A","ingredients":[{"recipe":"b","amount":2},'
        '{"recipe":"B","amount":0.5,"optional":true}],"steps":[]},'
        '{"title":"B","serves":1,"ingredients":[],"steps":[]}]\n'
    )
    assert_output("json", text, expected)


@pytest.mark.parametrize(
    "call, expected",
    [
        ("buy --only Pizza", "flour: 500 g\nsalt\ntomato: 3\nwater: 300 ml\n"),
        ("buy", "flour: 1.5 kg\nsalt\ntomato: 3\nwater: 900 ml\n"),
        ("names --only Pizza", "flour\nsalt\ntomato\nwater\n"),
    ],
)
def test_buy_and_names_replace_the_line(call, expected):
    assert_output(call, PIZZA + DOUGH, expected)


NESTED = (
    "# A\nserves: 9\n- @B: 3\n- Egg: 1\n"
    "# B\nserves: 2\n- @C: 4\n- egg: 1\n"
    "# C\nserves: 8\n- EGG: 4\n- oil: 2 ?\n"
)


@pytest.mark.parametrize(
    "call, found",
    [
        ("buy --only A", "EGG: 5.5\n"),
        ("buy --all --only A", "EGG: 5.5\noil: 1.5\n"),
        ("names --only A", "EGG\noil\n"),
    ],
)
def test_any_depth(call, found):
    assert_output(call, NESTED, found)


def test_optional_line_makes_all_it_brings_optional():
    text = "# A\n- @B: 1 ?\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n- egg: 1\n"
    assert_output("buy --only A", text, "nothing\n")
    assert_output("buy --all --only A", text, "egg: 1\n")
    assert_output("names --only A", text, "egg\n")


def test_very_long_chain_and_circle():
    count = 3000
    chain = "".join(f"# {n}\nserves: 1\n- @{n + 1}: 1\n" for n in range(count))
    end = f"# {count}\nserves: 1\n"
    assert_output("buy --only 0", chain + end + "- egg: 1\n", "egg: 1\n")
    result = "".join(f"line {3 * n + 3}: circular recipe\n" for n in range(count + 1))
    assert_output("check", chain + end + "- @0: 1\n", result, 1)
