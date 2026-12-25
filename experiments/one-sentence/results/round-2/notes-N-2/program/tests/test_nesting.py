"""Recipes inside recipes."""
import pytest

from test_all_errors import check_lines
from test_main import call, run
from test_optional import printed

PIZZA = (
    "# Pizza\nserves: 4\n- @ dough : 2\n- FLOUR: 10 g\n- @Sauce: 1 ?\n"
    "# Dough\nserves: 4\n- flour: 1 kg\n- Salt\n"
    "# Sauce\nserves: 2\n- tomato: 3\n- salt: 4 g\n"
)


def test_show_and_scale_keep_the_line():
    text = b"# A\nserves: 2\n-@  Big   Dough:1/2?\n# big dough\nserves: 1"
    shown = ("# A", "serves: 2", "- @Big Dough: 0.5 ?", "", "# big dough", "serves: 1")
    assert run("show", text) == printed(*shown)
    scaled = call(["scale", "8", "--only", "A"], text)
    assert scaled == printed("# A", "serves: 8", "- @Big Dough: 2 ?")


def test_json():
    result = call(["json", "--only", "A"], b"# A\n- @b: 2\n- @B: 1?\n# B\nserves: 1")
    assert result == printed(
        '[{"title":"A","ingredients":[{"recipe":"b","amount":2},'
        '{"recipe":"B","amount":1,"optional":true}],"steps":[]}]'
    )


def test_buy_replaces_the_line_and_keeps_the_recipe_of_its_own():
    assert run("buy", PIZZA.encode()) == printed(
        "FLOUR: 1.51 kg", "Salt: 4 g", "tomato: 3"
    )


def test_buy_one_recipe_with_and_without_optional_lines():
    only = ["buy", "--only", "pizza"]
    assert call(only, PIZZA.encode()) == printed("FLOUR: 510 g", "Salt")
    assert call([*only, "--all"], PIZZA.encode()) == printed(
        "FLOUR: 510 g", "Salt: 2 g", "tomato: 1.5"
    )


def test_names_replaces_the_line_optional_or_not():
    result = call(["names", "--only", "Pizza"], PIZZA.encode())
    assert result == printed("FLOUR", "Salt", "tomato")


def test_spelling_is_that_of_the_first_place_in_the_text():
    text = b"# A\n- @B: 1\n- EGG\n# B\nserves: 1\n- egg"
    assert call(["names", "--only", "A"], text) == printed("EGG")


def test_a_recipe_used_twice_and_optional_inside():
    text = (
        b"# A\n- @B: 1\n- @C: 1\n# B\nserves: 1\n- @D: 1\n# C\nserves: 1\n"
        b"- @D: 2 ?\n# D\nserves: 1\n- egg: 1\n"
    )
    assert call(["buy", "--only", "A"], text) == printed("egg: 1")
    assert call(["buy", "--only", "A", "--all"], text) == printed("egg: 3")


def test_very_deep_and_often_shared():
    recipes = [
        f"# r{i}\nserves: 2\n- @r{i + 1}: 1\n- @r{i + 1}: 1\n" for i in range(3000)
    ]
    text = "".join(recipes) + "# r3000\nserves: 1\n- egg: 1\n"
    assert call(["buy", "--only", "r0"], text.encode()) == printed("egg: 2")


@pytest.mark.parametrize(
    ["line", "message"],
    [
        ("- @", "missing name"),
        ("- @ : 2", "missing name"),
        ("- @?", "missing name"),
        ("- @A", "bad amount"),
        ("- @A: 0", "bad amount"),
        ("- @X: 2 g", "bad amount"),
        ("- @X: 2", "unknown recipe"),
        ("- @B: 2", "no serves"),
        ("- @A: 2", "no serves"),
    ],
)
def test_messages(line, message):
    check_lines(f"# A\n{line}\n# B", f"2: {message}")


def test_every_line_on_a_circle_is_check_lines():
    text = (
        "# A\nserves: 1\n- @B: 1\n- @D: 1\n# B\nserves: 1\n- @C: 1\n- @A: 1 ?\n"
        "# C\nserves: 1\n- @A: 1\n- @C: 1\n# D\nserves: 1\nx"
    )
    circle = [f"{number}: circular recipe" for number in (3, 7, 8, 11, 12)]
    check_lines(text, *circle, "15: unknown line")


@pytest.mark.parametrize(
    "back, message",
    [("- @A: 1 g", "bad amount"), ("- @A: 1", "no serves")],
)
def test_a_wrong_line_closes_no_circle(back, message):
    serves = "" if message == "no serves" else "serves: 1\n"
    text = f"# A\n{serves}- @B: 1\n# B\nserves: 1\n{back}"
    number = text.count("\n") + 1
    check_lines(text, f"{number}: {message}")


def test_recipe_with_a_wrong_title():
    text = "# A\nserves: 1\n# a\nserves: x\n- @A: 1\n- @Z: 1\n#\nserves: 1\n- @A: 1"
    check_lines(
        text,
        "3: duplicate title",
        "4: bad value",
        "6: unknown recipe",
        "7: missing text",
    )


def test_other_commands_report_the_first_line():
    result = run("titles", b"# A\n- @Z: 1\nx")
    assert result == (b"line 2: unknown recipe\n", 1)
