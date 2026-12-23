import pytest
from test_optional import output, run

PIZZA = (
    "# Pizza\nserves: 2\n- @Dough: 2\n- cheese: 100 g\n"
    "# Dough\nserves: 4\n- flour: 1 kg\n- salt\n- oil: 2 ?\n"
)


def wrong(*messages):
    return 1, "".join(f"line {message}\n" for message in messages), ""


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- @Dough: 2", "- @Dough: 2"),
        ("-@ \t dough  :1 1/2?", "- @dough: 1.5 ?"),
    ],
)
def test_show(line, shown):
    text = f"# A\n{line}\n# Dough\nserves: 1"
    assert output(text, "show")[1] == shown


def test_scale_calculates_the_amount_of_the_line_only():
    assert output(PIZZA, "scale", "6", "--only", "pizza") == [
        "# Pizza",
        "serves: 6",
        "- @Dough: 6",
        "- cheese: 300 g",
    ]


def test_json():
    text = "# A\n- @ b : 2 ?\n# B\nserves: 1"
    assert output(text, "json") == [
        '[{"title":"A","ingredients":[{"recipe":"b","amount":2,"optional":true}],'
        '"steps":[]},{"title":"B","serves":1,"ingredients":[],"steps":[]}]'
    ]


def test_buy_multiplies_and_keeps_the_recipe_of_its_own():
    assert output(PIZZA, "buy", "--only", "Pizza") == [
        "cheese: 100 g",
        "flour: 500 g",
        "salt",
    ]
    assert output(PIZZA, "buy") == ["cheese: 100 g", "flour: 1.5 kg", "salt"]


def test_buy_all():
    assert output(PIZZA, "buy", "--all", "--only", "Pizza") == [
        "cheese: 100 g",
        "flour: 500 g",
        "oil: 1",
        "salt",
    ]


def test_names_at_any_depth_spelled_as_first_brought():
    text = "# A\n- @B: 1\n- EGG\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n- egg"
    assert output(text, "names") == ["egg"]


def test_amounts_at_any_depth():
    text = "# A\n- @B: 3\n# B\nserves: 2\n- @C: 4\n# C\nserves: 3\n- egg: 1"
    assert output(text, "buy", "--only", "A") == ["egg: 2"]


def test_all_brought_by_an_optional_line_is_optional():
    text = "# A\n- @B: 1 ?\n# B\nserves: 1\n- @C: 1\n# C\nserves: 1\n- egg"
    assert output(text, "buy", "--only", "A") == ["nothing"]
    assert output(text, "buy", "--only", "A", "--all") == ["egg"]


def test_very_deep_chain():
    chain = "".join(f"# {i}\nserves: 1\n- @{i + 1}: 1\n" for i in range(1500))
    text = chain + "# 1500\nserves: 1\n- egg: 1"
    assert output(text, "buy", "--only", "0") == ["egg: 1"]


@pytest.mark.parametrize(
    "line, message",
    [
        ("- @", "missing name"),
        ("- @ ?", "missing name"),
        ("- @: 2", "missing name"),
        ("- @Tea", "bad amount"),
        ("- @Tea:", "bad amount"),
        ("- @Tea: 0", "bad amount"),
        ("- @Tea: 2 g", "bad amount"),
        ("- @Tea: 2", "unknown recipe"),
        ("- @B: 2", "no serves"),
        ("- @A: 2", "no serves"),
    ],
)
def test_wrong_line(line, message):
    assert run(f"# A\n{line}\n# B", "check") == wrong(f"2: {message}")


def test_recipe_containing_itself():
    text = "# A\nserves: 1\n- @a: 1"
    assert run(text, "check") == wrong("3: circular recipe")


def test_every_line_on_a_circle_and_no_other():
    text = (
        "# X\nserves: 1\n- @A: 1\n"
        "# A\nserves: 1\n- @B: 1\n"
        "# B\nserves: 1\n- @A: 1\n- @C: 1\n"
        "# C\nserves: 1"
    )
    expected = wrong("6: circular recipe", "9: circular recipe")
    assert run(text, "check") == expected


@pytest.mark.parametrize(
    "text, message",
    [
        ("# A\nserves: 1\n- @B: 1\n# B\nserves: 1\n- @A: 1 g", "6: bad amount"),
        ("# A\n- @B: 1\n# B\nserves: 1\n- @A: 1", "5: no serves"),
    ],
)
def test_wrong_line_closes_no_circle(text, message):
    assert run(text, "check") == wrong(message)


def test_errors_in_text_order():
    text = "# A\n- @Z: 1\nwater"
    expected = wrong("2: unknown recipe", "3: unknown line")
    assert run(text, "check") == expected
    assert run(text, "titles") == wrong("2: unknown recipe")
