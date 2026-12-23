"""The warning of low stock: pieces in open orders do not count."""

from test_delivery import entry
from test_main import receive, run, take
from test_minimum import lows, minimum, set_to
from test_orders import numbered, order
from test_returns import give_back
from test_shipping import cancel, part, ship, shipped, short
from test_redo import REDO, redone
from test_undo import UNDO, undone


def test_the_example():
    answers = run(
        receive("tea", "shelf", 10),
        minimum("tea", 5),
        order("ann", entry("tea", 6)),
        ship(1),
    )
    assert answers[2:] == [
        {**numbered(1), "low": ["tea"]},
        shipped(part("tea", "shelf", 6)),
    ]


def test_low_only_below_the_minimum():
    answers = lows(
        receive("tea", "shelf", 10),
        minimum("tea", 5),
        order("ann", entry("tea", 5)),
        order("bob", entry("tea", 1)),
    )
    assert answers == [None, None, None, ["tea"]]


def test_all_open_orders_and_lines_count():
    answers = lows(
        receive("tea", "shelf", 5),
        receive("tea", "cellar", 5),
        minimum("tea", 5),
        order("ann", entry("tea", 2), entry("tea", 2)),
        order("bob", entry("tea", 2)),
    )
    assert answers == [None, None, None, None, ["tea"]]


def test_more_ordered_than_in_stock():
    answers = lows(order("ann", entry("tea", 3)), minimum("tea", 1))
    assert answers == [None, ["tea"]]


def test_an_item_without_a_minimum_is_never_low():
    answers = lows(
        order("ann", entry("tea", 3)),
        minimum("jam", 1),
        minimum("jam", 0),
        order("bob", entry("jam", 3)),
    )
    assert answers == [None, ["jam"], None, None]


def test_order_names_the_newly_low_items_sorted():
    answers = lows(
        minimum("tea", 1),
        minimum("jam", 1),
        minimum("ale", 1),
        receive("tea", "shelf", 1),
        receive("jam", "shelf", 1),
        order("ann", entry("tea", 1), entry("jam", 1), entry("ale", 1)),
    )
    assert answers[-1] == ["jam", "tea"]


def test_cancelled_orders_do_not_count():
    answers = lows(
        receive("tea", "shelf", 5),
        minimum("tea", 5),
        order("ann", entry("tea", 1)),
        cancel(1),
        order("bob", entry("tea", 1)),
    )
    assert answers == [None, None, ["tea"], None, ["tea"]]


def test_shipped_orders_do_not_count():
    answers = lows(
        receive("tea", "shelf", 10),
        order("ann", entry("tea", 4)),
        ship(1),
        minimum("tea", 6),
        take("tea", "shelf", 1),
    )
    assert answers == [None, None, None, None, ["tea"]]


def test_a_refused_shipment_keeps_the_order_open():
    answers = run(order("ann", entry("tea", 1)), ship(1), minimum("tea", 1))
    assert answers[1:] == [short("tea", 0), set_to("tea", 1, "tea")]


def test_returned_pieces_count_as_stock():
    answers = run(
        receive("tea", "shelf", 2),
        order("ann", entry("tea", 2)),
        ship(1),
        minimum("tea", 2),
        give_back(1, "tea", 2, "shelf"),
        take("tea", "shelf", 1),
    )
    assert answers[-1]["low"] == ["tea"]


def test_undo_and_redo_of_orders():
    answers = run(
        receive("tea", "shelf", 1),
        minimum("tea", 1),
        order("ann", entry("tea", 1)),
        UNDO,
        REDO,
        cancel(1),
        UNDO,
    )
    assert answers[3:] == [
        undone("order"),
        {**redone("order"), "low": ["tea"]},
        {"ok": {"order": 1}},
        {**undone("cancel"), "low": ["tea"]},
    ]
