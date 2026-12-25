"""Ingredients one can leave out."""
import pytest

from test_main import call, run

SOUP = (
    "# Soup\nserves: 2\n- PEPPER ?\n- parsley : 5 g\t \t?  \n- pepper: 1 g\n"
    "- water: 1 l\n-salt?\n"
)


def printed(*lines):
    return "".join(f"{line}\n" for line in lines).encode(), 0


def test_show_prints_the_mark_after_one_space():
    tidy = printed(
        "# Soup", "serves: 2", "- PEPPER ?", "- parsley: 5 g ?",
        "- pepper: 1 g", "- water: 1 l", "- salt ?",
    )
    assert run("show", SOUP.encode()) == tidy
    assert run("show", tidy[0]) == tidy


def test_scale_keeps_the_mark():
    scaled = printed(
        "# Soup", "serves: 4", "- PEPPER ?", "- parsley: 10 g ?",
        "- pepper: 2 g", "- water: 2 l", "- salt ?",
    )
    assert call(["scale", "4"], SOUP.encode()) == scaled


@pytest.mark.parametrize(
    "line, shown",
    [
        ("- pepper??", "- pepper? ?"),
        ("- pepper ? ?", "- pepper ? ?"),
        ("- egg: 1/2?", "- egg: 0.5 ?"),
        ("- why? not", "- why? not"),
        ("- pepper?: 2", "- pepper?: 2"),
        ("> Salt?", "> Salt?"),
    ],
)
def test_only_one_mark_at_the_end_counts(line, shown):
    assert run("show", f"# A\n{line}".encode()) == printed("# A", shown)


@pytest.mark.parametrize(
    "line, message",
    [
        ("- ?", "missing name"),
        ("-?", "missing name"),
        ("- : 3 ?", "missing name"),
        ("- egg: ?", "bad amount"),
        ("- egg: 3 ??", "bad amount"),
    ],
)
def test_the_rest_is_read_like_any_ingredient(line, message):
    assert run("check", f"# A\n{line}".encode()) == (f"line 2: {message}\n".encode(), 1)


def test_json_marks_optional_ingredients_with_the_last_key():
    result = run("json", b"# A\n- egg: 2 kg ?\n- salt?\n- oil")
    assert result == printed(
        '[{"title":"A","ingredients":['
        '{"name":"egg","amount":2,"unit":"kg","optional":true},'
        '{"name":"salt","optional":true},{"name":"oil"}],"steps":[]}]'
    )


def test_names_lists_optional_ingredients():
    assert run("names", SOUP.encode()) == printed("parsley", "PEPPER", "salt", "water")


def test_buy_leaves_optional_ingredients_out():
    # The spelling of an optional line does not count either.
    assert run("buy", SOUP.encode()) == printed("pepper: 1 g", "water: 1 l")


@pytest.mark.parametrize(
    "arguments",
    [["buy", "--all"], ["--only", "Soup", "buy", "--all"], ["buy", "--all", "--only", "soup"]],
)
def test_buy_all_counts_every_ingredient(arguments):
    everything = printed("parsley: 5 g", "PEPPER: 1 g", "salt", "water: 1 l")
    assert call(arguments, SOUP.encode()) == everything


def test_buy_with_optional_ingredients_only():
    assert run("buy", b"# A\n- salt ?") == printed("nothing")


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["buy", "all"], "bad argument"),
        (["buy", "--ALL"], "bad argument"),
        (["buy", ""], "bad argument"),
        (["buy", "--all", "--all"], "too many arguments"),
        (["buy", "x", "y"], "too many arguments"),
        (["show", "--all"], "too many arguments"),
    ],
)
def test_wrong_calls(arguments, message):
    assert call(arguments, b"wrong") == (f"usage: {message}\n".encode(), 2)
