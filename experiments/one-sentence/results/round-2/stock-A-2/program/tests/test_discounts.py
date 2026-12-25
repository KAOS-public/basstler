"""Quantity discounts and the amounts of discounted order lines."""
import pytest



def discount(fewest, percent, item="tea"):
    return {"do": "discount", "item": item, "from": fewest,
            "percent": percent}


def price(cents, item="tea"):
    return {"do": "price", "item": item, "price": cents}


def order(*counts, item="tea"):
    return {"do": "order", "customer": "ann",
            "lines": [{"item": item, "count": count} for count in counts]}


def shown(ask, number=1):
    return ask({"do": "show-order", "order": number})["ok"]


def amounts(ask, number=1):
    return [line["amount"] for line in shown(ask, number)["lines"]]


UNDO = {"do": "undo"}
REDO = {"do": "redo"}


def test_answer_repeats_the_discount_with_the_item_as_name(ask):
    assert ask(discount(10, 15, item=" Tea ")) == {
        "ok": {"item": "tea", "from": 10, "percent": 15}}


@pytest.mark.parametrize("count, amount", [(9, 297), (10, 281), (11, 309)])
def test_discount_holds_from_its_count_on(ask, count, amount):
    ask(price(33))
    ask(discount(10, 15))
    ask(order(count))
    line = shown(ask)["lines"][0]
    assert (line["price"], line["amount"]) == (33, amount)


@pytest.mark.parametrize("cents, percent, amount", [
    (1, 50, 1), (5, 50, 3), (1, 51, 0), (1, 49, 1), (7, 100, 0),
])
def test_half_a_cent_is_rounded_upwards(ask, cents, percent, amount):
    ask(price(cents))
    ask(discount(1, percent))
    ask(order(1))
    assert amounts(ask) == [amount]


def test_joined_entries_count_together(ask):
    ask(price(100))
    ask(discount(10, 10))
    ask(order(4, 6))
    assert amounts(ask) == [900]


def test_separate_orders_do_not_count_together(ask):
    ask(price(100))
    ask(discount(10, 10))
    ask(order(5))
    ask(order(5))
    assert amounts(ask, 1) == amounts(ask, 2) == [500]


def test_order_amount_sums_the_rounded_lines(ask):
    for item in ["tea", "jam"]:
        ask(price(1, item))
        ask(discount(1, 50, item))
    ask({"do": "order", "customer": "ann", "lines": [
        {"item": "tea", "count": 1}, {"item": "jam", "count": 1}]})
    assert shown(ask)["amount"] == 2


@pytest.mark.parametrize("later", [discount(1, 50), discount(1, 0)])
def test_order_keeps_the_discount_it_was_made_with(ask, later):
    ask(price(100))
    ask(order(2))
    ask(discount(2, 10))
    ask(order(2))
    ask(later)
    assert amounts(ask, 1) == [200]
    assert amounts(ask, 2) == [180]


def test_new_discount_replaces_the_old_one(ask):
    ask(price(100))
    ask(discount(2, 50))
    ask(discount(5, 10))
    ask(order(4))
    ask(order(5))
    assert amounts(ask, 1) == [400]
    assert amounts(ask, 2) == [450]


def test_percent_zero_removes_the_discount(ask):
    ask(price(100))
    ask(discount(1, 50))
    assert ask(discount(1, 0)) == {
        "ok": {"item": "tea", "from": 1, "percent": 0}}
    ask(order(2))
    assert amounts(ask) == [200]


def test_undo_and_redo_of_discount(ask):
    ask(price(100))
    ask(discount(1, 10))
    ask(discount(1, 20))
    assert ask(UNDO) == {"ok": {"undone": "discount"}}
    ask(order(1))
    assert amounts(ask) == [90]
    ask(UNDO)
    assert ask(UNDO) == {"ok": {"undone": "discount"}}
    assert ask(REDO) == {"ok": {"redone": "discount"}}
    assert ask(REDO) == {"ok": {"redone": "order"}}
    assert amounts(ask) == [90]


def test_redone_order_has_the_same_discount(ask):
    ask(price(100))
    ask(discount(1, 10))
    ask(order(1))
    ask(UNDO)
    ask(REDO)
    assert amounts(ask) == [90]


@pytest.mark.parametrize("field, value, error", [
    ("item", "?", "bad-name"),
    ("from", 0, "bad-count"),
    ("from", 1_000_001, "bad-count"),
    ("from", None, "bad-count"),
    ("percent", -1, "bad-count"),
    ("percent", 101, "bad-count"),
    ("percent", 1.5, "bad-count"),
    ("percent", True, "bad-count"),
    ("percent", None, "bad-count"),
])
def test_wrong_field_is_refused(ask, field, value, error):
    assert ask({**discount(1, 10), field: value}) == {
        "error": error, "field": field}
    assert ask(UNDO) == {"error": "nothing-to-undo"}
