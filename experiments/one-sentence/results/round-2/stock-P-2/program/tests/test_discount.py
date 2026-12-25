import pytest

from test_main import NOTHING_TO_UNDO, UNDO, bad_count, bad_name, undone
from test_main import entry, order, show
from test_prices import price
from test_redo import REDO, redone


def discount(item, lowest_count, percent):
    return {"do": "discount", "item": item, "from": lowest_count, "percent": percent}


def given(item, lowest_count, percent):
    return {"ok": {"item": item, "from": lowest_count, "percent": percent}}


def line(item, count, cents, amount):
    return {"item": item, "count": count, "price": cents, "amount": amount}


def assert_shows(ask, number, *lines):
    """Check the lines that show-order gives, and that the order sums them."""
    shown = ask(show(number))["ok"]
    assert shown["lines"] == list(lines)
    assert shown["amount"] == sum(each["amount"] for each in lines)


def test_example_of_the_requirement(ask):
    assert ask(discount("tea", 10, 15)) == given("tea", 10, 15)
    ask(price("tea", 33))
    ask(order("ann", entry("tea", 11)))
    assert_shows(ask, 1, line("tea", 11, 33, 309))


@pytest.mark.parametrize("count, amount", [(9, 900), (10, 850), (11, 935)])
def test_discount_starts_at_its_count(ask, count, amount):
    ask(price("tea", 100))
    ask(discount(" TEA ", 10, 15))
    ask(order("ann", entry("tea", count)))
    assert_shows(ask, 1, line("tea", count, 100, amount))


def test_joined_entries_count_together(ask):
    ask(price("tea", 100))
    ask(discount("tea", 10, 50))
    ask(order("ann", entry("tea", 4), entry("Tea", 6)))
    assert_shows(ask, 1, line("tea", 10, 100, 500))


@pytest.mark.parametrize(
    "cents, percent, amount",
    [(1, 50, 1), (1, 51, 0), (1, 49, 1), (3, 50, 2), (250, 100, 0), (250, 0, 250)],
)
def test_amount_is_rounded_half_up(ask, cents, percent, amount):
    ask(price("tea", cents))
    ask(discount("tea", 1, percent))
    ask(order("ann", entry("tea", 1)))
    assert_shows(ask, 1, line("tea", 1, cents, amount))


def test_order_sums_the_rounded_lines(ask):
    for item in ["tea", "jam"]:
        ask(price(item, 1))
        ask(discount(item, 1, 50))
    ask(order("ann", entry("tea", 1), entry("jam", 1)))
    assert_shows(ask, 1, line("tea", 1, 1, 1), line("jam", 1, 1, 1))


def test_order_keeps_the_discounts_of_its_time(ask):
    ask(price("tea", 100))
    ask(order("ann", entry("tea", 5)))
    ask(discount("tea", 5, 10))
    ask(order("bob", entry("tea", 5)))
    ask(discount("tea", 6, 20))
    ask(order("cat", entry("tea", 5)))
    assert_shows(ask, 1, line("tea", 5, 100, 500))
    assert_shows(ask, 2, line("tea", 5, 100, 450))
    assert_shows(ask, 3, line("tea", 5, 100, 500))


def test_percent_0_removes_the_discount(ask):
    ask(price("tea", 100))
    ask(discount("tea", 1, 10))
    assert ask(discount("tea", 7, 0)) == given("tea", 7, 0)
    ask(order("ann", entry("tea", 8)))
    assert_shows(ask, 1, line("tea", 8, 100, 800))


def test_undo_and_redo_of_discount(ask):
    ask(price("tea", 100))
    ask(discount("tea", 1, 10))
    ask(discount("tea", 1, 20))
    assert ask(UNDO) == undone("discount")
    ask(order("ann", entry("tea", 1)))
    assert_shows(ask, 1, line("tea", 1, 100, 90))
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == undone("discount")
    assert ask(REDO) == redone("discount")
    ask(order("ann", entry("tea", 1)))
    assert_shows(ask, 1, line("tea", 1, 100, 90))


@pytest.mark.parametrize("lowest_count, percent", [(1, 0), (1_000_000, 100)])
def test_bounds_are_accepted(ask, lowest_count, percent):
    reply = ask(discount("tea", lowest_count, percent))
    assert reply == given("tea", lowest_count, percent)


WRONG_CALLS = [
    (discount("?", 0, 101), bad_name("item")),
    (discount("tea", 0, 101), bad_count("from")),
    (discount("tea", 1_000_001, 1), bad_count("from")),
    (discount("tea", "1", 1), bad_count("from")),
    (discount("tea", 1, -1), bad_count("percent")),
    (discount("tea", 1, 101), bad_count("percent")),
    (discount("tea", 1, 2.5), bad_count("percent")),
    (discount("tea", 1, True), bad_count("percent")),
    ({"do": "discount", "item": "tea", "from": 1}, bad_count("percent")),
]


@pytest.mark.parametrize("call, error", WRONG_CALLS)
def test_wrong_call_is_refused_and_changes_nothing(ask, call, error):
    assert ask(call) == error
    assert ask(UNDO) == NOTHING_TO_UNDO
