import json

import pytest


def receive(item, place, count):
    return {"do": "receive", "item": item, "place": place, "count": count}


def stock(item):
    return {"do": "stock", "item": item}


def listing(*places):
    return {
        "ok": {
            "total": sum(count for _, count in places),
            "places": [{"place": place, "count": count} for place, count in places],
        }
    }


def test_receive_answers_count_at_that_place(ask):
    assert ask(receive("tea", "shelf", 5)) == {"ok": {"count": 5}}
    assert ask(receive("tea", "shelf", 2)) == {"ok": {"count": 7}}
    assert ask(receive("tea", "cellar", 1)) == {"ok": {"count": 1}}
    assert ask(receive("salt", "shelf", 3)) == {"ok": {"count": 3}}


def test_stock_lists_places_by_character_codes(ask):
    for place in ["shelf", "ab", "a1", "Zoo", "a-b"]:
        ask(receive("tea", place, 1))
    ask(receive("salt", "cellar", 9))
    assert ask(stock("tea")) == listing(
        ("a-b", 1), ("a1", 1), ("ab", 1), ("shelf", 1), ("zoo", 1)
    )


def test_stock_of_item_without_pieces_is_empty(ask):
    assert ask(stock("tea")) == listing()


def test_fields_not_described_are_ignored(ask):
    assert ask({**receive("tea", "shelf", 5), "note": "x"}) == {"ok": {"count": 5}}
    assert ask({**stock("tea"), "place": "attic"}) == listing(("shelf", 5))


@pytest.mark.parametrize(
    "request_",
    [{}, {"item": "tea"}, {"do": "sell"}, {"do": None}, {"do": ["stock"]}],
)
def test_unknown_or_missing_command(ask, request_):
    assert ask(request_) == {"error": "unknown-command"}
    assert ask(stock("tea")) == listing()


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def move(item, source, target, count):
    return {"do": "move", "item": item, "from": source, "to": target, "count": count}


def not_enough(have):
    return {"error": "not-enough", "have": have}


def test_take_answers_count_left_at_that_place(ask):
    ask(receive("tea", "shelf", 5))
    ask(receive("tea", "cellar", 4))
    assert ask(take("tea", "shelf", 2)) == {"ok": {"count": 3}}
    assert ask(stock("tea")) == listing(("cellar", 4), ("shelf", 3))


def test_taking_all_pieces_unlists_the_place(ask):
    ask(receive("tea", "shelf", 2))
    assert ask(take("tea", "shelf", 2)) == {"ok": {"count": 0}}
    assert ask(stock("tea")) == listing()


def test_take_more_than_held_changes_nothing(ask):
    ask(receive("tea", "shelf", 2))
    assert ask(take("tea", "shelf", 3)) == not_enough(2)
    assert ask(take("tea", "cellar", 1)) == not_enough(0)
    assert ask(take("salt", "shelf", 1)) == not_enough(0)
    assert ask(stock("tea")) == listing(("shelf", 2))
    assert ask(stock("salt")) == listing()


def test_move_answers_counts_at_both_places(ask):
    ask(receive("tea", "shelf", 3))
    assert ask(move("tea", "shelf", "cellar", 1)) == {"ok": {"from": 2, "to": 1}}
    assert ask(move("tea", "shelf", "cellar", 2)) == {"ok": {"from": 0, "to": 3}}
    assert ask(stock("tea")) == listing(("cellar", 3))


def test_move_more_than_held_changes_nothing(ask):
    ask(receive("tea", "shelf", 2))
    assert ask(move("tea", "shelf", "cellar", 3)) == not_enough(2)
    assert ask(move("tea", "attic", "shelf", 1)) == not_enough(0)
    assert ask(move("salt", "shelf", "cellar", 1)) == not_enough(0)
    assert ask(stock("tea")) == listing(("shelf", 2))
    assert ask(stock("salt")) == listing()


@pytest.mark.parametrize("count", [1, 3])
def test_move_to_same_place_is_refused(ask, count):
    ask(receive("tea", "shelf", 2))
    assert ask(move("tea", "shelf", "shelf", count)) == {"error": "same-place"}
    assert ask(stock("tea")) == listing(("shelf", 2))


def bad_name(field):
    return {"error": "bad-name", "field": field}


@pytest.mark.parametrize(
    "written, name",
    [
        ("Tea", "tea"),
        ("  TEA  ", "tea"),
        ("a", "a"),
        ("Z9-", "z9-"),
        ("a" * 20, "a" * 20),
        ("   " + "A" * 20 + "   ", "a" * 20),
    ],
)
def test_names_are_cleaned_before_use(ask, written, name):
    assert ask(receive(written, written, 2)) == {"ok": {"count": 2}}
    assert ask(stock(name)) == listing((name, 2))
    assert ask(stock(written)) == listing((name, 2))


def test_every_command_cleans_its_names(ask):
    ask(receive("Tea", " Shelf", 5))
    assert ask(take(" TEA", "SHELF ", 1)) == {"ok": {"count": 4}}
    moved = ask(move("tea ", " sHelf ", "Cellar", 1))
    assert moved == {"ok": {"from": 3, "to": 1}}
    assert ask(stock(" tEa ")) == listing(("cellar", 1), ("shelf", 3))


def test_move_between_spellings_of_one_place_is_refused(ask):
    assert ask(move("tea", "Shelf", " shelf ", 1)) == {"error": "same-place"}


@pytest.mark.parametrize(
    "wrong",
    [
        "",
        "   ",
        "a" * 21,
        "1tea",
        "-tea",
        "green tea",
        "tea_1",
        "\ttea",
        "tea\n",
        "\u00a0tea",
        "th\u00e9",
        "\u212a",  # Kelvin sign, which str.lower() turns into k
        "\u017f",  # long s, which matches s when case is ignored
        "a\u0661",  # a digit, but not one of 0 to 9
        None,
        5,
        True,
        ["tea"],
        {"name": "tea"},
    ],
)
def test_wrong_name_is_refused(ask, wrong):
    assert ask(stock(wrong)) == bad_name("item")
    assert ask(receive("tea", wrong, 1)) == bad_name("place")
    assert ask(stock("tea")) == listing()


@pytest.mark.parametrize(
    "request_, fields",
    [
        (receive("tea", "shelf", 1), ["item", "place"]),
        (take("tea", "shelf", 1), ["item", "place"]),
        (move("tea", "shelf", "cellar", 1), ["item", "from", "to"]),
        (stock("tea"), ["item"]),
    ],
)
def test_first_wrong_or_missing_name_is_reported(ask, request_, fields):
    for position, field in enumerate(fields):
        later_wrong = {**request_, **dict.fromkeys(fields[position:], "?")}
        assert ask(later_wrong) == bad_name(field)
        missing = {key: value for key, value in request_.items() if key != field}
        assert ask(missing) == bad_name(field)


@pytest.mark.parametrize("do", ["Stock", " stock", "STOCK"])
def test_command_is_not_cleaned(ask, do):
    assert ask({"do": do, "item": "tea"}) == {"error": "unknown-command"}


def bad_count(field="count"):
    return {"error": "bad-count", "field": field}


AMOUNT_REQUESTS = [
    receive("tea", "shelf", 1),
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
]


@pytest.mark.parametrize("request_", AMOUNT_REQUESTS)
@pytest.mark.parametrize(
    "wrong",
    [0, -1, 1_000_001, 10**30, 5.0, 1.5, "5", "", True, False, None, [5], {"n": 5}],
)
def test_wrong_amount_is_refused(ask, request_, wrong):
    ask(receive("tea", "shelf", 2))
    assert ask({**request_, "count": wrong}) == bad_count()
    assert ask(stock("tea")) == listing(("shelf", 2))


@pytest.mark.parametrize("request_", AMOUNT_REQUESTS)
def test_missing_amount_is_refused(ask, request_):
    without = {key: value for key, value in request_.items() if key != "count"}
    assert ask(without) == bad_count()


@pytest.mark.parametrize(
    "written",
    ["5.0", "1e3", "1E+3", "-0", "NaN", "Infinity", "1" * 5000, "-" + "1" * 5000],
    ids=lambda written: written[:10],
)
def test_amount_is_checked_as_written(ask, written):
    line = json.dumps(receive("tea", "shelf", "?")).replace('"?"', written)
    assert ask(line) == bad_count()
    assert ask(stock("tea")) == listing()


def test_bounds_of_amounts_are_accepted(ask):
    assert ask(receive("tea", "shelf", 1)) == {"ok": {"count": 1}}
    assert ask(receive("tea", "shelf", 1_000_000)) == {"ok": {"count": 1_000_001}}
    moved = ask(move("tea", "shelf", "cellar", 1_000_000))
    assert moved == {"ok": {"from": 1, "to": 1_000_000}}
    assert ask(take("tea", "cellar", 1_000_000)) == {"ok": {"count": 0}}


@pytest.mark.parametrize(
    "request_, error",
    [
        (receive("?", "shelf", 0), bad_name("item")),
        (receive("tea", "?", 0), bad_name("place")),
        (take("tea", "?", 0), bad_name("place")),
        (move("tea", "shelf", "?", 0), bad_name("to")),
        (move("tea", "shelf", "shelf", 0), bad_count()),
        (take("tea", "shelf", 1_000_001), bad_count()),
        (move("tea", "attic", "shelf", 0), bad_count()),
    ],
)
def test_fields_are_checked_in_order_before_anything_else(ask, request_, error):
    assert ask(request_) == error


def place(name):
    return {"do": "place", "place": name}


ITEMS = {"do": "items"}


def at_place(*items):
    return {"ok": [{"item": item, "count": count} for item, count in items]}


def in_all(*items):
    return {"ok": [{"item": item, "total": total} for item, total in items]}


def test_place_and_items_list_what_is_where(ask):
    ask(receive("tea", "shelf", 2))
    ask(receive("coffee", "shelf", 4))
    ask(receive("tea", "cellar", 1))
    ask(receive("salt", "cellar", 7))
    assert ask(place("shelf")) == at_place(("coffee", 4), ("tea", 2))
    assert ask(place("cellar")) == at_place(("salt", 7), ("tea", 1))
    assert ask(ITEMS) == in_all(("coffee", 4), ("salt", 7), ("tea", 3))


def test_lists_are_sorted_by_character_codes(ask):
    for item in ["tea", "ab", "a1", "Zoo", "a-b"]:
        ask(receive(item, "shelf", 1))
    names = ["a-b", "a1", "ab", "tea", "zoo"]
    assert ask(place("shelf")) == at_place(*((name, 1) for name in names))
    assert ask(ITEMS) == in_all(*((name, 1) for name in names))


def test_lists_are_empty_without_pieces(ask):
    assert ask(ITEMS) == in_all()
    assert ask(place("attic")) == at_place()
    ask(receive("tea", "shelf", 1))
    assert ask(place("attic")) == at_place()
    ask(take("tea", "shelf", 1))
    assert ask(place("shelf")) == at_place()
    assert ask(ITEMS) == in_all()


def test_lists_follow_moves_and_refusals(ask):
    ask(receive("tea", "shelf", 2))
    ask(move("tea", "shelf", "cellar", 2))
    ask(take("salt", "attic", 1))
    ask(move("salt", "attic", "shelf", 1))
    assert ask(place("shelf")) == at_place()
    assert ask(place("attic")) == at_place()
    assert ask(place("cellar")) == at_place(("tea", 2))
    assert ask(ITEMS) == in_all(("tea", 2))


def test_place_cleans_its_name_and_ignores_other_fields(ask):
    ask(receive("tea", "shelf", 2))
    assert ask({**place("  SHELF "), "item": "?"}) == at_place(("tea", 2))
    assert ask({**ITEMS, "place": "?", "count": 0}) == in_all(("tea", 2))


@pytest.mark.parametrize("wrong", ["", "?", "a" * 21, None, 5, ["shelf"]])
def test_place_refuses_wrong_name(ask, wrong):
    assert ask(place(wrong)) == bad_name("place")


def test_place_refuses_missing_name(ask):
    assert ask({"do": "place"}) == bad_name("place")


UNDO = {"do": "undo"}
NOTHING_TO_UNDO = {"error": "nothing-to-undo"}


def undone(name):
    return {"ok": {"undone": name}}


def everything(ask):
    """Return all that can be asked about the items and places of these tests."""
    requests = [ITEMS, stock("tea"), stock("salt"), place("shelf"), place("cellar")]
    return [ask(request) for request in requests]


def test_undo_takes_back_changes_one_by_one_to_the_start(ask):
    changes = [
        receive("tea", "shelf", 5),
        receive("salt", "cellar", 2),
        take("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 4),
        take("salt", "cellar", 2),
        receive("tea", "shelf", 3),
    ]
    before = []
    for change in changes:
        before.append(everything(ask))
        assert "ok" in ask(change)
    for change, earlier in zip(reversed(changes), reversed(before)):
        assert ask(UNDO) == undone(change["do"])
        assert everything(ask) == earlier
    assert ask(UNDO) == NOTHING_TO_UNDO
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_without_changes_has_nothing_to_take_back(ask):
    assert ask(UNDO) == NOTHING_TO_UNDO
    ask(stock("tea"))
    ask(take("tea", "shelf", 1))
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_passes_over_questions_and_errors(ask):
    ask(receive("tea", "shelf", 2))
    ask(stock("tea"))
    ask(place("shelf"))
    ask(ITEMS)
    ask(take("tea", "shelf", 3))
    ask(move("tea", "shelf", "shelf", 1))
    ask(receive("tea", "shelf", 0))
    ask({"do": "sell"})
    assert ask(UNDO) == undone("receive")
    assert ask(stock("tea")) == listing()
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_changes_after_undo_can_be_taken_back(ask):
    ask(receive("tea", "shelf", 2))
    ask(receive("tea", "shelf", 3))
    ask(UNDO)
    assert ask(take("tea", "shelf", 1)) == {"ok": {"count": 1}}
    assert ask(UNDO) == undone("take")
    assert ask(stock("tea")) == listing(("shelf", 2))
    assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_has_no_limit(ask):
    for _ in range(1500):
        ask(receive("tea", "shelf", 1))
    for _ in range(1500):
        assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO
    assert ask(stock("tea")) == listing()


def test_undo_ignores_other_fields(ask):
    ask(receive("tea", "shelf", 2))
    assert ask({**UNDO, "item": "?", "count": 0}) == undone("receive")


def entry(item, count):
    return {"item": item, "count": count}


def delivery(place_name, *lines):
    return {"do": "delivery", "place": place_name, "lines": list(lines)}


def test_delivery_answers_sum_of_pieces(ask):
    ask(receive("tea", "shelf", 1))
    request_ = delivery("shelf", entry("tea", 5), entry("jam", 2))
    assert ask(request_) == {"ok": {"pieces": 7}}
    assert ask(place("shelf")) == at_place(("jam", 2), ("tea", 6))


def test_delivery_adds_up_repeated_items_and_cleans_names(ask):
    request_ = delivery(" Shelf", entry("Tea", 1_000_000), entry(" TEA ", 1_000_000))
    assert ask(request_) == {"ok": {"pieces": 2_000_000}}
    assert ask(stock("tea")) == listing(("shelf", 2_000_000))


def test_delivery_is_undone_as_one_change(ask):
    ask(receive("tea", "shelf", 1))
    ask(delivery("shelf", entry("tea", 2), entry("tea", 3), entry("jam", 1)))
    assert ask(UNDO) == undone("delivery")
    assert ask(ITEMS) == in_all(("tea", 1))
    assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO


def bad_list():
    return {"error": "bad-list", "field": "lines"}


@pytest.mark.parametrize("wrong", [[], None, "tea", 5, True, {}, entry("tea", 1)])
def test_delivery_refuses_wrong_list(ask, wrong):
    assert ask({**delivery("shelf"), "lines": wrong}) == bad_list()
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_delivery_refuses_missing_list(ask):
    assert ask({"do": "delivery", "place": "shelf"}) == bad_list()


def test_delivery_checks_place_before_list(ask):
    assert ask({"do": "delivery", "place": "?"}) == bad_name("place")
    assert ask(delivery("?", entry("?", 0))) == bad_name("place")


@pytest.mark.parametrize(
    "wrong, error",
    [
        (entry("?", 0), bad_name("item")),
        (entry("jam", 0), bad_count()),
        ({"item": "jam"}, bad_count()),
        ({"count": 1}, bad_name("item")),
        ({}, bad_name("item")),
        (None, bad_name("item")),
        (5, bad_name("item")),
        ("jam", bad_name("item")),
        (["jam", 1], bad_name("item")),
    ],
)
def test_delivery_with_wrong_entry_changes_nothing(ask, wrong, error):
    ask(receive("tea", "shelf", 1))
    request_ = delivery("shelf", entry("tea", 5), wrong, entry("?", 0))
    assert ask(request_) == {**error, "line": 2}
    assert ask(ITEMS) == in_all(("tea", 1))
    assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO


def order(customer, *lines):
    return {"do": "order", "customer": customer, "lines": list(lines)}


def show(number):
    return {"do": "show-order", "order": number}


def ordered(number):
    return {"ok": {"order": number}}


def shown_line(item, count, price=0):
    return {**entry(item, count), "price": price, "amount": count * price}


def open_order(number, customer, *lines):
    """The answer that shows an open order of (item, count[, price]) lines."""
    shown = [shown_line(*line) for line in lines]
    return {
        "ok": {
            "order": number,
            "customer": customer,
            "state": "open",
            "lines": shown,
            "amount": sum(line["amount"] for line in shown),
        }
    }


UNKNOWN_ORDER = {"error": "unknown-order"}


def test_orders_are_numbered_and_shown(ask):
    assert ask(order("ann", entry("tea", 2))) == ordered(1)
    assert ask(order("bob", entry("jam", 1))) == ordered(2)
    assert ask(show(1)) == open_order(1, "ann", ("tea", 2))
    assert ask(show(2)) == open_order(2, "bob", ("jam", 1))


def test_order_joins_lines_of_one_item_and_cleans_names(ask):
    lines = [
        entry("tea", 1_000_000),
        entry("jam", 1),
        entry(" TEA ", 1_000_000),
        entry("ab", 3),
    ]
    assert ask(order(" Ann ", *lines)) == ordered(1)
    assert ask(show(1)) == open_order(
        1, "ann", ("tea", 2_000_000), ("jam", 1), ("ab", 3)
    )


def test_order_leaves_stock_as_it_is(ask):
    ask(receive("tea", "shelf", 1))
    assert ask(order("ann", entry("tea", 5), entry("jam", 2))) == ordered(1)
    assert ask(ITEMS) == in_all(("tea", 1))


@pytest.mark.parametrize(
    "wrong_order, error",
    [
        (order("?"), bad_name("customer")),
        ({"do": "order"}, bad_name("customer")),
        (order("ann"), bad_list()),
        ({"do": "order", "customer": "ann"}, bad_list()),
        (order("ann", entry("tea", 1), entry("?", 0)), {**bad_name("item"), "line": 2}),
        (order("ann", entry("tea", 0)), {**bad_count(), "line": 1}),
    ],
)
def test_wrong_order_is_not_kept(ask, wrong_order, error):
    assert ask(wrong_order) == error
    assert ask(show(1)) == UNKNOWN_ORDER
    assert ask(UNDO) == NOTHING_TO_UNDO
    assert ask(order("ann", entry("tea", 1))) == ordered(1)


@pytest.mark.parametrize(
    "wrong", [0, -1, 2, 10**30, "1", 1.0, 1.5, True, False, None, [1], {"order": 1}]
)
def test_show_order_refuses_unknown_number(ask, wrong):
    ask(order("ann", entry("tea", 1)))
    assert ask(show(wrong)) == UNKNOWN_ORDER


@pytest.mark.parametrize("written", ["1e0", "1.0", "1" * 5000], ids=["e", ".", "long"])
def test_order_number_is_checked_as_written(ask, written):
    ask(order("ann", entry("tea", 1)))
    assert ask(json.dumps(show("?")).replace('"?"', written)) == UNKNOWN_ORDER


def test_show_order_refuses_missing_number(ask):
    assert ask({"do": "show-order"}) == UNKNOWN_ORDER


def test_order_is_undone_and_its_number_used_again(ask):
    ask(receive("tea", "shelf", 1))
    ask(order("ann", entry("tea", 1)))
    ask(order("bob", entry("tea", 2)))
    ask(show(1))
    assert ask(UNDO) == undone("order")
    assert ask(show(2)) == UNKNOWN_ORDER
    assert ask(show(1)) == open_order(1, "ann", ("tea", 1))
    assert ask(order("cy", entry("jam", 1))) == ordered(2)
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == undone("order")
    assert ask(show(1)) == UNKNOWN_ORDER
    assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO
