from fractions import Fraction

import pytest

from recipes import Ingredient, Recipe, RecipeError, all_ingredients, parse


def test_reads_recipes_in_order():
    text = "# Soup\n- water\n> Boil it.\n# Tea\n> Steep.\n"
    assert parse(text) == [
        Recipe("Soup", [Ingredient("water")], ["Boil it."]),
        Recipe("Tea", [], ["Steep."]),
    ]


@pytest.mark.parametrize("text", ["", "\n", " \t \n\n\t"])
def test_text_without_recipes(text):
    assert parse(text) == []


@pytest.mark.parametrize("line", ["#Soup", "# Soup", " \t#\t  Soup \t "])
def test_blanks_do_not_count(line):
    assert parse(line) == [Recipe("Soup")]


def test_only_the_first_character_is_the_mark():
    assert parse("## Soup #1") == [Recipe("# Soup #1")]


@pytest.mark.parametrize("other", ["\r", "\x0c", "\u2028", "\xa0"])
def test_other_characters_are_text(other):
    assert parse(f"# a{other}b{other}") == [Recipe(f"a{other}b{other}")]


@pytest.mark.parametrize(
    "text, message",
    [
        ("water", "line 1: unknown line"),
        ("\x0c", "line 1: unknown line"),
        ("#", "line 1: missing text"),
        ("-", "line 1: missing text"),
        (" > \t", "line 1: missing text"),
        ("- water", "line 1: no recipe yet"),
        ("> Boil it.", "line 1: no recipe yet"),
        ("\n \n# Soup\n\nwater\n-", "line 5: unknown line"),
    ],
)
def test_first_wrong_line(text, message):
    with pytest.raises(RecipeError) as error:
        parse(text)
    assert str(error.value) == message


@pytest.mark.parametrize(
    "line, ingredient",
    [
        ("- salt", Ingredient("salt")),
        ("- egg: 3", Ingredient("egg", 3)),
        ("- flour: 200 g", Ingredient("flour", 200, "g")),
        ("-egg:3", Ingredient("egg", 3)),
        (" -\t brown sugar \t:\t 10 \t tbsp \t", Ingredient("brown sugar", 10, "tbsp")),
        ("- egg: " + "9" * 5000, Ingredient("egg", 10**5000 - 1)),
        ("- milk: 0.5 l", Ingredient("milk", Fraction(1, 2), "l")),
        ("- milk: 10.050", Ingredient("milk", Fraction(201, 20))),
        ("- milk: 0.001", Ingredient("milk", Fraction(1, 1000))),
        ("- butter: 1/2 cup", Ingredient("butter", Fraction(1, 2), "cup")),
        ("- sugar: 1 1/2 cup", Ingredient("sugar", Fraction(3, 2), "cup")),
        ("- sugar:\t12 \t 10/4", Ingredient("sugar", Fraction(29, 2))),
        ("- sugar: 3/2", Ingredient("sugar", Fraction(3, 2))),
        ("- sugar: 4/2 g", Ingredient("sugar", 2, "g")),
    ],
)
def test_ingredient_forms(line, ingredient):
    assert parse(f"# Soup\n{line}")[0].ingredients == [ingredient]


@pytest.mark.parametrize(
    "rest",
    [
        "",
        "200g",
        "0",
        "07",
        "-1",
        "+1",
        "1,5",
        "two",
        "0.0",
        "0.000 g",
        "00.5",
        "01.5",
        ".5",
        "5.",
        "1.2.3",
        "0. 5",
        "1 .5",
        "0.5l",
        "1 0.5",
        "1.5 1/2",
        "1/2 1/2",
        "1 2",
        "0/2",
        "1/0",
        "01/2",
        "1/02",
        "1 /2",
        "1/ 2",
        "1/2/3",
        "1.5/2",
        "1/2.0",
        "0 1/2",
        "01 1/2",
        "11/2cup",
        "1/2cup",
        "1-1/2",
        "1\xa01/2",
        "\u00bd",
        "g",
        "2 G",
        "2 kg.",
        "2 cl of",
        "2 é",
        "\u0663",
        "\u00b2",
        "2\xa0g",
        "3\r",
        "1: 2",
    ],
)
def test_bad_amount(rest):
    with pytest.raises(RecipeError) as error:
        parse(f"# Soup\n- flour: {rest}")
    assert str(error.value) == "line 2: bad amount"


@pytest.mark.parametrize(
    "text, message",
    [
        ("# Soup\n- : 3", "line 2: missing name"),
        ("# Soup\n-:", "line 2: missing name"),
        ("# Soup\n- \t: x", "line 2: missing name"),
        ("# Soup\n-", "line 2: missing text"),
        ("- : x", "line 1: no recipe yet"),
        ("- egg: 0", "line 1: no recipe yet"),
    ],
)
def test_order_of_messages(text, message):
    with pytest.raises(RecipeError) as error:
        parse(text)
    assert str(error.value) == message


def test_colons_in_titles_and_steps_are_text():
    assert parse("# A: 0\n> : x") == [Recipe("A: 0", steps=[": x"])]


def test_names_have_single_spaces_and_keep_their_letters():
    text = "#  Green \t Soup\n- Olive \t\t Oil : 2 l\n- sea   salt\n> Boil  \t it."
    assert parse(text) == [
        Recipe(
            "Green Soup",
            [Ingredient("Olive Oil", 2, "l"), Ingredient("sea salt")],
            ["Boil  \t it."],
        )
    ]


@pytest.mark.parametrize(
    "text, line",
    [
        ("# Soup\n# Soup", 2),
        ("# Olive  Oil\n- salt\n# olive\toil", 3),
        ("# Soup\n# Tea\n\n#  SOUP ", 4),
        ("# Soup\n# soup\nwater", 2),
    ],
)
def test_duplicate_title(text, line):
    with pytest.raises(RecipeError) as error:
        parse(text)
    assert str(error.value) == f"line {line}: duplicate title"


def test_wrong_line_before_a_duplicate_title_comes_first():
    with pytest.raises(RecipeError) as error:
        parse("# Soup\nwater\n# Soup")
    assert str(error.value) == "line 2: unknown line"


def test_titles_that_differ_in_more_than_letter_case():
    titles = [recipe.title for recipe in parse("# Maße\n# MASSE\n# Ma ße")]
    assert titles == ["Maße", "MASSE", "Ma ße"]


def test_same_ingredient_may_stand_several_times():
    recipe = parse("# Soup\n- Olive Oil\n- olive  oil: 2\n# Tea\n- OLIVE OIL")
    assert [item.name for item in recipe[0].ingredients] == [
        "Olive Oil",
        "olive oil",
    ]
    assert recipe[1].ingredients == [Ingredient("OLIVE OIL")]


def test_all_ingredients_in_the_order_of_the_text():
    recipes = parse("# A\n- b\n- a\n# B\n# C\n- b")
    assert [item.name for item in all_ingredients(recipes)] == ["b", "a", "b"]


@pytest.mark.parametrize(
    "line, servings",
    [
        ("serves: 4", 4),
        ("serves:1", 1),
        (" \tserves \t:\t 10 \t", 10),
        ("serves: " + "9" * 5000, 10**5000 - 1),
    ],
)
def test_information_line(line, servings):
    assert parse(f"# Soup\n{line}\n- salt") == [
        Recipe("Soup", [Ingredient("salt")], information={"serves": servings})
    ]


def test_every_recipe_has_its_own_information():
    recipes = parse("# A\nserves: 2\n> x\n# B\n# C\nserves: 3")
    assert [recipe.information for recipe in recipes] == [
        {"serves": 2},
        {},
        {"serves": 3},
    ]


@pytest.mark.parametrize(
    "value",
    [
        "",
        " \t",
        "0",
        "04",
        "-1",
        "+1",
        "1.5",
        "2.0",
        "1/2",
        "1 2",
        "four",
        "4 people",
        "4:",
        ": 4",
        "\u0663",
        "\u00b2",
        "4\r",
        "\xa04",
    ],
)
def test_bad_value(value):
    with pytest.raises(RecipeError) as error:
        parse(f"# Soup\nserves:{value}")
    assert str(error.value) == "line 2: bad value"


@pytest.mark.parametrize(
    "line",
    [
        "serves",
        "serves 4",
        ":",
        ": 4",
        "Serves: 4",
        "SERVES: 4",
        "serve: 4",
        "serves 4:",
        "ser ves: 4",
        "Time: 4 min",
        "serves\xa0: 4",
        "water: serves: 4",
    ],
)
@pytest.mark.parametrize("before", ["", "# Soup\n", "# Soup\n- salt\n"])
def test_line_without_mark_and_known_key(before, line):
    number = before.count("\n") + 1
    with pytest.raises(RecipeError) as error:
        parse(before + line)
    assert str(error.value) == f"line {number}: unknown line"


@pytest.mark.parametrize(
    "text, message",
    [
        ("serves: 4", "line 1: no recipe yet"),
        ("serves:", "line 1: no recipe yet"),
        ("# A\n- salt\nserves: 4", "line 3: too late"),
        ("# A\n> Boil.\nserves: 4", "line 3: too late"),
        ("# A\n- salt\nserves: 0", "line 3: too late"),
        ("# A\nserves: 4\n- salt\nserves: 0", "line 4: too late"),
        ("# A\nserves: 4\nserves: 4", "line 3: given twice"),
        ("# A\nserves: 4\nserves:", "line 3: given twice"),
        ("time: 5 min", "line 1: no recipe yet"),
        ("# A\n- salt\ntime: 5 min", "line 3: too late"),
        ("# A\ntime: 5 min\ntime: x", "line 3: given twice"),
    ],
)
def test_order_of_information_messages(text, message):
    with pytest.raises(RecipeError) as error:
        parse(text)
    assert str(error.value) == message


@pytest.mark.parametrize(
    "value, minutes",
    [
        ("1 min", 1),
        ("90 min", 90),
        ("2 h", 120),
        ("1 h 5 min", 65),
        ("1 h 60 min", 120),
        ("10 \t h \t 10 \t min \t", 610),
        ("9" * 5000 + " min", 10**5000 - 1),
    ],
)
def test_time_line(value, minutes):
    assert parse(f"# Soup\ntime: {value}")[0].information == {"time": minutes}


@pytest.mark.parametrize(
    "value",
    [
        "5",
        "",
        "h",
        "min",
        "0 min",
        "0 h",
        "0 h 5 min",
        "1 h 0 min",
        "05 min",
        "1h",
        "5min",
        "1 h5 min",
        "1 h 5min",
        "1h 5 min",
        "1.5 h",
        "1/2 h",
        "5 min 1 h",
        "1 h 5",
        "1 h 2 h",
        "5 min 5 min",
        "5 H",
        "5 mins",
        "5 hours",
        "1\xa0h",
        "\u0663 min",
    ],
)
def test_bad_time(value):
    with pytest.raises(RecipeError) as error:
        parse(f"# Soup\ntime: {value}")
    assert str(error.value) == "line 2: bad value"
