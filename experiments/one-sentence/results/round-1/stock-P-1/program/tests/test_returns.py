"""Returned goods: the command return."""

import pytest
from test_delivery import entry
from test_limit import full, limit
from test_listings import ITEMS, in_all
from test_main import places, receive, run, stock
from test_minimum import minimum
from test_orders import UNKNOWN_ORDER, order, show, shown
from test_shipping import cancel, in_state, ship
from test_undo import UNDO, undone


def give_back(number=1, item="tea", count=1, place="shelf"):
    return {
        "do": "return",
        "order": number,
        "item": item,
        "count": count,
        "place": place,
    }


def left(count):
    return {"ok": {"left": count}}


def too_many(count):
    return {"error": "too-many", "left": count}


def not_shipped(state):
    return {"error": "not-shipped", "state": state}


def sold(count=2):
    """Requests that leave order 1 shipped and no tea in stock."""
    return [
        receive("tea", "shelf", count),
        order("ann", entry("tea", count)),
        ship(1),
    ]


def after_sale(*requests, count=2):
    setup = sold(count)
    return run(*setup, *requests)[len(setup) :]


def test_return_puts_pieces_into_any_place():
    answers = after_sale(give_back(place="cellar"), stock("tea"))
    assert answers == [left(1), places(cellar=1)]


def test_returns_add_up_until_nothing_is_left():
    answers = after_sale(
        give_back(count=2), give_back(count=2), give_back(), give_back(), count=3
    )
    assert answers == [left(1), too_many(1), left(0), too_many(0)]


def test_order_is_shown_as_before():
    answers = after_sale(give_back(), show(1))
    assert answers[1] == in_state("shipped", shown(1, "ann", entry("tea", 2)))


def test_lines_of_one_item_count_together():
    lines = [entry("tea", 1), entry("tea", 2)]
    answers = run(
        receive("tea", "shelf", 3), order("ann", *lines), ship(1), give_back(count=3)
    )
    assert answers[-1] == left(0)


def test_each_order_and_item_counts_for_itself():
    answers = run(
        receive("tea", "shelf", 4),
        receive("ale", "shelf", 2),
        order("ann", entry("tea", 2), entry("ale", 2)),
        order("bob", entry("tea", 2)),
        ship(1),
        ship(2),
        give_back(1, count=2),
        give_back(2),
        give_back(1, item="ale"),
    )
    assert answers[-3:] == [left(0), left(1), left(1)]


def test_item_not_in_the_order():
    assert after_sale(give_back(item="jam"), ITEMS) == [too_many(0), in_all()]


def test_names_are_normalized():
    answers = after_sale(give_back(item=" TEA ", place=" Shelf "), stock("tea"))
    assert answers == [left(1), places(shelf=1)]


@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None, [1], {}])
def test_unknown_order(number):
    assert after_sale(give_back(number, count=9)) == [UNKNOWN_ORDER]


@pytest.mark.parametrize("change, state", [([], "open"), ([cancel(1)], "cancelled")])
def test_only_a_shipped_order(change, state):
    request = give_back(item="jam", count=9)
    answers = run(order("ann", entry("tea", 1)), *change, request)
    assert answers[-1] == not_shipped(state)


@pytest.mark.parametrize(
    "wrong, error, field",
    [
        ({"item": "?", "count": 0}, "bad-name", "item"),
        ({"count": 0, "place": "?"}, "bad-count", "count"),
        ({"place": "?"}, "bad-name", "place"),
    ],
)
def test_fields_are_checked_before_the_order(wrong, error, field):
    request = {**give_back(number=9), **wrong}
    assert run(request) == [{"error": error, "field": field}]


def test_full_place_changes_nothing():
    answers = after_sale(
        limit("shelf", 1), give_back(count=2), ITEMS, give_back(count=1)
    )
    assert answers[1:] == [full(1), in_all(), left(1)]


def test_too_many_wins_over_a_full_place():
    answers = after_sale(limit("shelf", 1), give_back(count=3))
    assert answers[1] == too_many(2)


def test_undo_takes_back_a_return():
    answers = after_sale(give_back(), give_back(), UNDO, stock("tea"), give_back())
    assert answers[2:] == [undone("return"), places(shelf=1), left(0)]


def test_a_failed_return_is_not_undone():
    answers = after_sale(give_back(count=3), UNDO)
    assert answers[1] == undone("ship")


def test_a_return_does_not_report_low_items():
    answers = after_sale(minimum("tea", 5), give_back())
    assert answers[1] == left(1)
