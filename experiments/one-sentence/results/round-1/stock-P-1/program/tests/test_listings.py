"""What is where: the commands place and items."""

import pytest
from test_main import bad_name, move, receive, run, take


def place(name):
    return {"do": "place", "place": name}


ITEMS = {"do": "items"}


def at_place(*pairs):
    return {"ok": [{"item": item, "count": count} for item, count in pairs]}


def in_all(*pairs):
    return {"ok": [{"item": item, "total": total} for item, total in pairs]}


def test_place_and_items():
    answers = run(
        receive("tea", "shelf", 2),
        receive("coffee", "shelf", 4),
        receive("tea", "cellar", 1),
        place("shelf"),
        ITEMS,
    )
    assert answers[3:] == [
        at_place(("coffee", 4), ("tea", 2)),
        in_all(("coffee", 4), ("tea", 3)),
    ]


def test_nothing_stored():
    assert run(place("shelf"), ITEMS) == [at_place(), in_all()]


def test_place_never_used():
    answers = run(receive("tea", "shelf", 1), place("cellar"))
    assert answers[1] == at_place()


def test_taken_items_are_not_listed():
    answers = run(
        receive("tea", "shelf", 2),
        take("tea", "shelf", 2),
        place("shelf"),
        ITEMS,
    )
    assert answers[2:] == [at_place(), in_all()]


def test_moved_pieces_are_listed_where_they_are():
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "cellar", 2),
        place("shelf"),
        place("cellar"),
        ITEMS,
    )
    assert answers[2:] == [at_place(), at_place(("tea", 2)), in_all(("tea", 2))]


def test_sorted_by_character_codes():
    names = ["b", "a", "a2", "a10", "a-1"]
    ordered = [(name, 1) for name in ["a", "a-1", "a10", "a2", "b"]]
    answers = run(*(receive(n, "shelf", 1) for n in names), place("shelf"), ITEMS)
    assert answers[-2:] == [at_place(*ordered), in_all(*ordered)]


def test_spellings_of_a_place_mean_the_same():
    answers = run(receive(" TEA", "Shelf", 1), place("  sHELF "))
    assert answers[1] == at_place(("tea", 1))


@pytest.mark.parametrize("name", ["", "1a", "a b", None, 1, []])
def test_bad_place_name(name):
    assert run(place(name)) == [bad_name("place")]


def test_missing_place():
    assert run({"do": "place"}) == [bad_name("place")]


def test_items_ignores_extra_fields():
    assert run({**ITEMS, "place": "?", "item": 1}) == [in_all()]
