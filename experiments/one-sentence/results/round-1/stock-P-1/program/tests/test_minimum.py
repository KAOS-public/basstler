"""Warning of low stock: the command minimum and the key low."""

import pytest
from test_delivery import delivery, entry
from test_main import move, receive, run, short_of, stock, take
from test_orders import order
from test_shipping import cancel, ship
from test_undo import NOTHING, UNDO, undone


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def set_to(item, count, *low):
    answer = {"ok": {"item": item, "minimum": count}}
    return {**answer, "low": list(low)} if low else answer


def lows(*requests):
    return [answer.get("low") for answer in run(*requests)]


def test_the_examples():
    answers = run(
        receive("tea", "shelf", 7), minimum("tea", 5), take("tea", "shelf", 3)
    )
    assert answers[1:] == [set_to("tea", 5), {"ok": {"count": 4}, "low": ["tea"]}]


@pytest.mark.parametrize("count, low", [(4, None), (5, None), (6, ["tea"])])
def test_low_means_smaller_than_the_minimum(count, low):
    assert lows(receive("tea", "shelf", 5), minimum("tea", count))[1] == low


def test_minimum_of_an_item_never_received():
    answers = run(minimum(" Tea ", 1000000), stock("tea"), {"do": "items"})
    assert answers == [
        set_to("tea", 1000000, "tea"),
        {"ok": {"total": 0, "places": []}},
        {"ok": []},
    ]


def test_total_counts_all_places():
    answers = lows(
        receive("tea", "shelf", 3),
        receive("tea", "cellar", 3),
        minimum("tea", 6),
        move("tea", "shelf", "cellar", 3),
        take("tea", "cellar", 1),
    )
    assert answers == [None, None, None, None, ["tea"]]


def test_already_low_is_not_named_again():
    answers = lows(
        minimum("tea", 5),
        minimum("tea", 9),
        receive("tea", "shelf", 2),
        take("tea", "shelf", 1),
        stock("tea"),
    )
    assert answers == [["tea"], None, None, None, None]


def test_low_again_after_being_filled_up():
    answers = lows(
        receive("tea", "shelf", 5),
        minimum("tea", 5),
        take("tea", "shelf", 1),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
    )
    assert answers == [None, None, ["tea"], None, ["tea"]]


def test_zero_removes_the_minimum():
    answers = run(
        minimum("tea", 2),
        minimum("tea", 0),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
        minimum("milk", 0),
    )
    assert answers[1] == set_to("tea", 0)
    assert answers[3:] == [{"ok": {"count": 0}}, set_to("milk", 0)]


def test_order_names_all_items_sorted_and_ship_names_none():
    names = ["b", "a2", "a10", "a-z", "a"]
    answers = run(
        delivery("shelf", *[entry(name, 1) for name in names]),
        *[minimum(name, 1) for name in names],
        order("ann", *[entry(name, 1) for name in names]),
        cancel(1),
        order("ann", *[entry(name, 1) for name in names]),
        ship(2),
    )
    ordered = ["a", "a-z", "a10", "a2", "b"]
    assert [a.get("low") for a in answers[-4:]] == [ordered, None, ordered, None]


def test_undo_can_make_items_low():
    answers = run(
        minimum("tea", 2),
        receive("tea", "shelf", 2),
        UNDO,
        minimum("tea", 0),
        UNDO,
        UNDO,
        UNDO,
    )
    assert answers[2:] == [
        {**undone("receive"), "low": ["tea"]},
        set_to("tea", 0),
        {**undone("minimum"), "low": ["tea"]},
        undone("minimum"),
        NOTHING,
    ]


def test_undo_brings_back_the_earlier_minimum():
    answers = lows(
        receive("tea", "shelf", 3),
        minimum("tea", 5),
        minimum("tea", 1),
        UNDO,
        minimum("tea", 6),
    )
    assert answers == [None, ["tea"], None, ["tea"], None]


def test_errors_name_nothing_and_change_nothing():
    answers = run(
        receive("tea", "shelf", 1),
        minimum("tea", 1),
        take("tea", "shelf", 2),
        minimum("tea", -1),
        take("tea", "shelf", 1),
    )
    assert answers[2] == short_of(1)
    assert answers[3] == {"error": "bad-count", "field": "count"}
    assert answers[4]["low"] == ["tea"]


@pytest.mark.parametrize("count", [-1, 1000001, 1.0, True, "1", None])
def test_bad_count(count):
    assert run(minimum("tea", count), UNDO) == [
        {"error": "bad-count", "field": "count"},
        NOTHING,
    ]


def test_item_is_checked_first():
    assert run(minimum("?", -1)) == [{"error": "bad-name", "field": "item"}]
