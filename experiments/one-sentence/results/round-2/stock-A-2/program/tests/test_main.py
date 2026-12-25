import json
import subprocess
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
UNKNOWN = {"error": "unknown-command"}


@pytest.fixture
def ask():
    """Send one line to a running program and return its answer."""
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
    ) as program:
        def send(request):
            line = request if isinstance(request, str) else json.dumps(request)
            program.stdin.write(line + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        yield send
        program.stdin.close()
    assert program.returncode == 0


def receive(item, place, count):
    return {"do": "receive", "item": item, "place": place, "count": count}


def stock(item):
    return {"do": "stock", "item": item}


def test_receive_answers_count_at_that_place(ask):
    assert ask(receive("tea", "shelf", 5)) == {"ok": {"count": 5}}
    assert ask(receive("tea", "cellar", 2)) == {"ok": {"count": 2}}
    assert ask(receive("tea", "shelf", 3)) == {"ok": {"count": 8}}


def test_stock_lists_places_sorted_by_character_codes(ask):
    for place in ["shelf", "a1", "zoo", "a-z", "attic"]:
        ask(receive("tea", place, 1))
    answer = ask(stock("tea"))["ok"]
    assert answer["total"] == 5
    assert [p["place"] for p in answer["places"]] == [
        "a-z", "a1", "attic", "shelf", "zoo"]


def test_stock_keeps_items_apart(ask):
    ask(receive("tea", "shelf", 5))
    ask(receive("salt", "shelf", 7))
    assert ask(stock("tea")) == {
        "ok": {"total": 5, "places": [{"place": "shelf", "count": 5}]}}


def test_stock_of_item_without_pieces_is_empty(ask):
    empty = {"ok": {"total": 0, "places": []}}
    assert ask(stock("tea")) == empty


def test_extra_fields_are_ignored(ask):
    assert ask({**receive("tea", "shelf", 1), "note": "x"}) == {
        "ok": {"count": 1}}


@pytest.mark.parametrize("request_line", [
    {}, {"do": "sell"}, {"do": None}, {"do": ["stock"]},
    "[]", "5", "not json", "",
])
def test_other_or_missing_do_is_unknown(ask, request_line):
    assert ask(request_line) == UNKNOWN
    assert ask(receive("tea", "shelf", 1)) == {"ok": {"count": 1}}


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def move(item, source, target, count):
    return {"do": "move", "item": item, "from": source, "to": target,
            "count": count}


def not_enough(have):
    return {"error": "not-enough", "have": have}


def held(ask, item):
    return {p["place"]: p["count"] for p in ask(stock(item))["ok"]["places"]}


def test_take_answers_count_left_at_that_place(ask):
    ask(receive("tea", "shelf", 5))
    ask(receive("tea", "cellar", 4))
    assert ask(take("tea", "shelf", 2)) == {"ok": {"count": 3}}
    assert held(ask, "tea") == {"cellar": 4, "shelf": 3}


def test_taking_all_pieces_drops_the_place(ask):
    ask(receive("tea", "shelf", 2))
    assert ask(take("tea", "shelf", 2)) == {"ok": {"count": 0}}
    assert ask(stock("tea")) == {"ok": {"total": 0, "places": []}}


def test_move_answers_counts_of_both_places(ask):
    ask(receive("tea", "shelf", 3))
    assert ask(move("tea", "shelf", "cellar", 1)) == {
        "ok": {"from": 2, "to": 1}}
    assert ask(move("tea", "shelf", "cellar", 2)) == {
        "ok": {"from": 0, "to": 3}}
    assert held(ask, "tea") == {"cellar": 3}


@pytest.mark.parametrize("request_object", [
    take("tea", "shelf", 3), move("tea", "shelf", "cellar", 3),
])
def test_not_enough_changes_nothing(ask, request_object):
    ask(receive("tea", "shelf", 2))
    assert ask(request_object) == not_enough(2)
    assert held(ask, "tea") == {"shelf": 2}


@pytest.mark.parametrize("request_object", [
    take("tea", "attic", 1), move("tea", "attic", "cellar", 1),
])
def test_not_enough_at_place_without_the_item(ask, request_object):
    assert ask(request_object) == not_enough(0)
    ask(receive("tea", "shelf", 2))
    assert ask(request_object) == not_enough(0)
    assert held(ask, "tea") == {"shelf": 2}


@pytest.mark.parametrize("count", [1, 9])
def test_move_to_the_same_place_is_refused(ask, count):
    ask(receive("tea", "shelf", 2))
    assert ask(move("tea", "shelf", "shelf", count)) == {"error": "same-place"}
    assert held(ask, "tea") == {"shelf": 2}


def bad_name(field):
    return {"error": "bad-name", "field": field}


@pytest.mark.parametrize("spelling", ["Tea", " tea", "TEA", "  tEa  "])
def test_spellings_of_a_name_mean_the_same(ask, spelling):
    ask(receive("tea", "shelf", 5))
    assert ask(receive(spelling, " SHELF ", 1)) == {"ok": {"count": 6}}
    assert ask(take(spelling, "Shelf", 2)) == {"ok": {"count": 4}}
    assert ask(move(spelling, "SHELF", "Cellar ", 1)) == {
        "ok": {"from": 3, "to": 1}}
    assert held(ask, spelling) == {"cellar": 1, "shelf": 3}


def test_places_are_compared_as_names(ask):
    ask(receive("tea", "shelf", 2))
    assert ask(move("tea", "shelf", " SHELF", 1)) == {"error": "same-place"}
    assert held(ask, "tea") == {"shelf": 2}


@pytest.mark.parametrize("name", [
    "a", "a" * 20, "  " + "a" * 20 + "  ", "a-1", "a-",
])
def test_valid_names_are_accepted(ask, name):
    assert ask(receive(name, name, 1)) == {"ok": {"count": 1}}
    assert held(ask, name) == {name.strip(" "): 1}


@pytest.mark.parametrize("name", [
    "", "   ", "a" * 21, "1tea", "-tea", "green tea", "tea_1", "tea.",
    "\ttea", "tea\n", "\u00a0tea", "\u00e4ther", "t\u00e9a",
    "\u212aiwi", "\u017falt", "\u0130ce", "tea\u0661",
    None, 5, True, ["tea"], {"name": "tea"},
])
def test_invalid_names_are_refused(ask, name):
    assert ask(receive(name, "shelf", 1)) == bad_name("item")
    assert ask(receive("tea", name, 1)) == bad_name("place")
    assert held(ask, "tea") == {}


@pytest.mark.parametrize("request_object, field", [
    (receive("tea", "shelf", 1), "item"),
    (receive("tea", "shelf", 1), "place"),
    (take("tea", "shelf", 1), "item"),
    (take("tea", "shelf", 1), "place"),
    (move("tea", "shelf", "cellar", 1), "item"),
    (move("tea", "shelf", "cellar", 1), "from"),
    (move("tea", "shelf", "cellar", 1), "to"),
    (stock("tea"), "item"),
])
def test_missing_or_bad_name_reports_its_field(ask, request_object, field):
    ask(receive("tea", "shelf", 2))
    missing = {k: v for k, v in request_object.items() if k != field}
    assert ask(missing) == bad_name(field)
    assert ask({**request_object, field: "?"}) == bad_name(field)
    assert held(ask, "tea") == {"shelf": 2}


@pytest.mark.parametrize("request_object, field", [
    (receive("?", "?", 1), "item"),
    (take("?", "?", 1), "item"),
    (move("?", "?", "?", 1), "item"),
    (move("tea", "?", "?", 1), "from"),
    (move("tea", "shelf", "?", 9), "to"),
])
def test_first_wrong_name_is_reported(ask, request_object, field):
    reordered = dict(reversed(list(request_object.items())))
    assert ask(reordered) == bad_name(field)


@pytest.mark.parametrize("command", ["Stock", " stock", "STOCK"])
def test_command_is_not_treated_as_a_name(ask, command):
    assert ask({"do": command, "item": "tea"}) == UNKNOWN


def bad_count(field):
    return {"error": "bad-count", "field": field}


COUNTING_REQUESTS = [
    receive("tea", "shelf", 1),
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
]


@pytest.mark.parametrize("request_object", COUNTING_REQUESTS)
@pytest.mark.parametrize("count", [
    0, -1, 1000001, 10**30, 5.0, 1.5, 1e3, float("nan"), float("inf"),
    "5", "", True, False, None, [1], {"count": 1},
])
def test_wrong_count_is_refused(ask, request_object, count):
    ask(receive("tea", "shelf", 2))
    assert ask({**request_object, "count": count}) == bad_count("count")
    assert held(ask, "tea") == {"shelf": 2}


@pytest.mark.parametrize("request_object", COUNTING_REQUESTS)
def test_missing_count_is_refused(ask, request_object):
    ask(receive("tea", "shelf", 2))
    missing = {k: v for k, v in request_object.items() if k != "count"}
    assert ask(missing) == bad_count("count")
    assert held(ask, "tea") == {"shelf": 2}


@pytest.mark.parametrize("number", [
    "5.0", "1e3", "1E+3", "10e-1", "-0", "9" * 5000, "-" + "9" * 5000,
])
def test_count_is_judged_as_written(ask, number):
    line = ('{"do": "receive", "item": "tea", "place": "shelf", '
            f'"count": {number}}}')
    assert ask(line) == bad_count("count")
    assert held(ask, "tea") == {}


@pytest.mark.parametrize("count", [1, 1000000])
def test_bounds_of_count_are_accepted(ask, count):
    assert ask(receive("tea", "shelf", count)) == {"ok": {"count": count}}
    assert ask(move("tea", "shelf", "cellar", count)) == {
        "ok": {"from": 0, "to": count}}
    assert ask(take("tea", "cellar", count)) == {"ok": {"count": 0}}


def test_held_pieces_may_exceed_the_bound_of_one_call(ask):
    ask(receive("tea", "shelf", 1000000))
    assert ask(receive("tea", "shelf", 1)) == {"ok": {"count": 1000001}}


@pytest.mark.parametrize("request_object, answer", [
    (receive("?", "shelf", 0), bad_name("item")),
    (take("tea", "?", 0), bad_name("place")),
    (move("tea", "shelf", "?", 0), bad_name("to")),
    (move("tea", "shelf", "shelf", 0), bad_count("count")),
    (take("tea", "attic", 1000001), bad_count("count")),
])
def test_wrong_fields_come_first_in_field_order(ask, request_object, answer):
    reordered = dict(reversed(list(request_object.items())))
    assert ask(reordered) == answer


def place(name):
    return {"do": "place", "place": name}


ITEMS = {"do": "items"}


def test_place_and_items_answer_as_described(ask):
    ask(receive("tea", "shelf", 2))
    ask(receive("coffee", "shelf", 4))
    ask(receive("tea", "cellar", 1))
    assert ask(place("shelf")) == {"ok": [
        {"item": "coffee", "count": 4}, {"item": "tea", "count": 2}]}
    assert ask(ITEMS) == {"ok": [
        {"item": "coffee", "total": 4}, {"item": "tea", "total": 3}]}


def test_lists_are_sorted_by_character_codes(ask):
    for item in ["tea", "a1", "zoo", "a-z", "Attic"]:
        ask(receive(item, "shelf", 1))
    names = ["a-z", "a1", "attic", "tea", "zoo"]
    assert [entry["item"] for entry in ask(place("shelf"))["ok"]] == names
    assert [entry["item"] for entry in ask(ITEMS)["ok"]] == names


def test_lists_without_pieces_are_empty(ask):
    assert ask(place("shelf")) == {"ok": []}
    assert ask(ITEMS) == {"ok": []}
    ask(receive("tea", "shelf", 2))
    assert ask(place("attic")) == {"ok": []}
    ask(take("tea", "shelf", 2))
    assert ask(place("shelf")) == {"ok": []}
    assert ask(ITEMS) == {"ok": []}


def test_lists_follow_moves(ask):
    ask(receive("tea", "shelf", 2))
    ask(move("tea", "shelf", "cellar", 2))
    assert ask(place("shelf")) == {"ok": []}
    assert ask(place(" CELLAR ")) == {"ok": [{"item": "tea", "count": 2}]}
    assert ask(ITEMS) == {"ok": [{"item": "tea", "total": 2}]}


@pytest.mark.parametrize("request_object", [
    {"do": "place"}, place("?"), place(5),
])
def test_place_refuses_missing_or_bad_name(ask, request_object):
    assert ask(request_object) == bad_name("place")


def test_items_ignores_extra_fields(ask):
    assert ask({**ITEMS, "place": "?"}) == {"ok": []}


UNDO = {"do": "undo"}
NOTHING_TO_UNDO = {"error": "nothing-to-undo"}


def undone(command):
    return {"ok": {"undone": command}}


def everything(ask):
    """Return all that the program tells about what it holds."""
    items = ask(ITEMS)
    places = ["shelf", "cellar"]
    return (items, [ask(place(name)) for name in places],
            [ask(stock(entry["item"])) for entry in items["ok"]])


def test_undo_takes_back_changes_one_by_one_to_the_start(ask):
    changes = [
        receive("tea", "shelf", 5),
        receive("salt", "cellar", 2),
        take("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 4),
        take("salt", "cellar", 2),
    ]
    states = []
    for change in changes:
        states.append(everything(ask))
        assert "ok" in ask(change)
    for change, state in zip(reversed(changes), reversed(states)):
        assert ask(UNDO) == undone(change["do"])
        assert everything(ask) == state
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_without_changes_has_nothing_to_take_back(ask):
    assert ask(UNDO) == NOTHING_TO_UNDO
    assert ask(UNDO) == NOTHING_TO_UNDO
    ask(receive("tea", "shelf", 1))
    assert ask(UNDO) == undone("receive")


@pytest.mark.parametrize("request_object", [
    stock("tea"), place("shelf"), ITEMS, {"do": "sell"}, "not json",
    take("tea", "shelf", 9), move("tea", "shelf", "cellar", 9),
    move("tea", "shelf", "shelf", 1), receive("?", "shelf", 1),
    receive("tea", "shelf", 0), stock("?"),
])
def test_undo_passes_over_questions_and_errors(ask, request_object):
    ask(receive("tea", "shelf", 2))
    ask(take("tea", "shelf", 1))
    ask(request_object)
    assert ask(UNDO) == undone("take")
    assert held(ask, "tea") == {"shelf": 2}


def test_changes_after_undo_can_be_undone(ask):
    ask(receive("tea", "shelf", 2))
    ask(receive("tea", "shelf", 3))
    assert ask(UNDO) == undone("receive")
    ask(move("tea", "shelf", "cellar", 1))
    assert ask({**UNDO, "note": "x"}) == undone("move")
    assert held(ask, "tea") == {"shelf": 2}
    assert ask(UNDO) == undone("receive")
    assert held(ask, "tea") == {}
    assert ask(UNDO) == NOTHING_TO_UNDO


def delivery(place_name, *lines):
    return {"do": "delivery", "place": place_name, "lines": list(lines)}


def entry(item, count):
    return {"item": item, "count": count}


def test_delivery_answers_sum_of_pieces(ask):
    assert ask(delivery("shelf", entry("tea", 5), entry("jam", 2))) == {
        "ok": {"pieces": 7}}
    assert ask(place("shelf")) == {"ok": [
        {"item": "jam", "count": 2}, {"item": "tea", "count": 5}]}


def test_delivery_adds_up_repeated_items(ask):
    ask(receive("tea", "shelf", 1))
    assert ask(delivery(" SHELF ", entry("tea", 2), entry(" Tea", 3))) == {
        "ok": {"pieces": 5}}
    assert held(ask, "tea") == {"shelf": 6}


def test_delivery_may_exceed_the_bound_of_one_count(ask):
    lines = [entry("tea", 1000000)] * 2
    assert ask(delivery("shelf", *lines)) == {"ok": {"pieces": 2000000}}


def test_undo_takes_back_a_whole_delivery(ask):
    ask(receive("tea", "shelf", 1))
    ask(delivery("shelf", entry("tea", 2), entry("jam", 4), entry("tea", 3)))
    assert ask(UNDO) == undone("delivery")
    assert held(ask, "tea") == {"shelf": 1}
    assert held(ask, "jam") == {}
    assert ask(UNDO) == undone("receive")


@pytest.mark.parametrize("lines", [
    None, [], {}, "tea", "", 0, 5, True, entry("tea", 1),
])
def test_delivery_refuses_what_is_no_list_of_entries(ask, lines):
    refused = {"error": "bad-list", "field": "lines"}
    assert ask({"do": "delivery", "place": "shelf", "lines": lines}) == refused
    assert ask({"do": "delivery", "place": "shelf"}) == refused
    assert ask(ITEMS) == {"ok": []}


@pytest.mark.parametrize("wrong, answer", [
    (entry("?", 1), bad_name("item")),
    (entry("?", 0), bad_name("item")),
    (entry("tea", 0), bad_count("count")),
    ({"item": "tea"}, bad_count("count")),
    ({}, bad_name("item")),
    (None, bad_name("item")),
    ("tea", bad_name("item")),
    (["tea", 1], bad_name("item")),
])
def test_wrong_entry_is_reported_with_its_line(ask, wrong, answer):
    ask(receive("tea", "shelf", 1))
    request_object = delivery("shelf", entry("tea", 2), wrong, entry("?", 0))
    assert ask(request_object) == {**answer, "line": 2}
    assert held(ask, "tea") == {"shelf": 1}
    assert ask(UNDO) == undone("receive")


def test_place_is_checked_before_the_list(ask):
    assert ask({"do": "delivery", "lines": []}) == bad_name("place")
    assert ask(delivery("?", entry("?", 0))) == bad_name("place")


def order(customer, *lines):
    return {"do": "order", "customer": customer, "lines": list(lines)}


def show_order(number):
    return {"do": "show-order", "order": number}


def ordered(number):
    return {"ok": {"order": number}}


def priced(item, count, price=0):
    return {**entry(item, count), "price": price, "amount": count * price}


def shown(number, customer, *lines):
    """Return the answer for an open order. Lines without a price cost 0."""
    lines = [priced(line["item"], line["count"], line.get("price", 0))
             for line in lines]
    return {"ok": {"order": number, "customer": customer, "state": "open",
                   "lines": lines,
                   "amount": sum(line["amount"] for line in lines)}}


UNKNOWN_ORDER = {"error": "unknown-order"}


def test_orders_are_numbered_from_one(ask):
    assert ask(order("ann", entry("tea", 2))) == ordered(1)
    assert ask(order("bob", entry("jam", 1))) == ordered(2)
    assert ask(show_order(1)) == shown(1, "ann", entry("tea", 2))
    assert ask(show_order(2)) == shown(2, "bob", entry("jam", 1))


def test_order_leaves_the_stock_and_may_exceed_it(ask):
    ask(receive("tea", "shelf", 1))
    assert ask(order("ann", entry("tea", 5), entry("jam", 2))) == ordered(1)
    assert held(ask, "tea") == {"shelf": 1}
    assert held(ask, "jam") == {}


def test_order_joins_entries_of_one_item_at_the_first(ask):
    ask(order(" Ann ", entry("tea", 1000000), entry("jam", 2),
              entry(" TEA", 1000000)))
    assert ask(show_order(1)) == shown(
        1, "ann", entry("tea", 2000000), entry("jam", 2))


@pytest.mark.parametrize("request_object, answer", [
    (order("?", entry("?", 0)), bad_name("customer")),
    ({"do": "order", "lines": [entry("tea", 1)]}, bad_name("customer")),
    (order("ann"), {"error": "bad-list", "field": "lines"}),
    (order("ann", entry("tea", 1), entry("?", 1)),
     {**bad_name("item"), "line": 2}),
    (order("ann", entry("tea", 0)), {**bad_count("count"), "line": 1}),
])
def test_refused_order_takes_no_number(ask, request_object, answer):
    assert ask(request_object) == answer
    assert ask(show_order(1)) == UNKNOWN_ORDER
    assert ask(order("ann", entry("tea", 1))) == ordered(1)


@pytest.mark.parametrize("number", [
    None, "1", 1.0, True, 0, -1, 2, [1], {}, 10 ** 30,
])
def test_show_order_refuses_what_is_no_existing_number(ask, number):
    ask(order("ann", entry("tea", 1)))
    assert ask(show_order(number)) == UNKNOWN_ORDER
    assert ask({"do": "show-order"}) == UNKNOWN_ORDER


def test_undo_takes_back_an_order_and_frees_its_number(ask):
    ask(order("ann", entry("tea", 1)))
    ask(order("bob", entry("tea", 2)))
    ask(show_order(2))
    assert ask(UNDO) == undone("order")
    assert ask(show_order(2)) == UNKNOWN_ORDER
    assert ask(show_order(1)) == shown(1, "ann", entry("tea", 1))
    assert ask(order("cat", entry("jam", 3))) == ordered(2)
    assert ask(show_order(2)) == shown(2, "cat", entry("jam", 3))


def ship(number):
    return {"do": "ship", "order": number}


def cancel(number):
    return {"do": "cancel", "order": number}


def taken(*pieces):
    return {"ok": {"taken": [{"item": item, "place": place_name, "count": count}
                             for item, place_name, count in pieces]}}


def state(ask, number):
    return ask(show_order(number))["ok"]["state"]


def test_ship_empties_small_remainders_first_line_by_line(ask):
    ask(receive("tea", "shelf", 3))
    ask(receive("tea", "cellar", 1))
    ask(receive("tea", "zoo", 4))
    ask(receive("salt", "a1", 1))
    ask(receive("salt", "a-z", 1))
    ask(order("ann", entry("tea", 1), entry("salt", 2), entry("tea", 1)))
    assert ask(ship(1)) == taken(
        ("tea", "cellar", 1), ("tea", "shelf", 1),
        ("salt", "a-z", 1), ("salt", "a1", 1))
    assert held(ask, "tea") == {"shelf": 2, "zoo": 4}
    assert held(ask, "salt") == {}
    assert state(ask, 1) == "shipped"


def test_ship_takes_the_fewest_first_and_equal_ones_by_name(ask):
    ask(receive("tea", "a", 5))
    ask(receive("tea", "b10", 2))
    ask(receive("tea", "b9", 2))
    ask(receive("tea", "c", 1))
    # Other items at a place do not count towards its order.
    ask(receive("salt", "c", 9))
    ask(order("ann", entry("tea", 7)))
    assert ask(ship(1)) == taken(
        ("tea", "c", 1), ("tea", "b10", 2), ("tea", "b9", 2), ("tea", "a", 2))
    assert held(ask, "tea") == {"a": 3}


def test_ship_chooses_places_anew_for_each_item(ask):
    ask(receive("tea", "cellar", 5))
    ask(receive("tea", "shelf", 2))
    ask(receive("salt", "cellar", 1))
    ask(receive("salt", "shelf", 4))
    ask(order("ann", entry("tea", 3), entry("salt", 2)))
    assert ask(ship(1)) == taken(
        ("tea", "shelf", 2), ("tea", "cellar", 1),
        ("salt", "cellar", 1), ("salt", "shelf", 1))


def test_ship_names_the_first_short_line_and_changes_nothing(ask):
    ask(receive("tea", "shelf", 5))
    ask(receive("salt", "shelf", 1))
    ask(receive("salt", "cellar", 1))
    ask(order("ann", entry("tea", 2), entry("salt", 3), entry("rice", 1)))
    assert ask(ship(1)) == {"error": "not-enough", "item": "salt", "have": 2}
    assert held(ask, "tea") == {"shelf": 5}
    assert held(ask, "salt") == {"cellar": 1, "shelf": 1}
    assert state(ask, 1) == "open"
    assert ask(UNDO) == undone("order")


def test_cancel_keeps_the_order_and_the_stock(ask):
    ask(receive("tea", "shelf", 2))
    ask(order("ann", entry("tea", 1)))
    assert ask(cancel(1)) == {"ok": {"order": 1}}
    assert state(ask, 1) == "cancelled"
    assert held(ask, "tea") == {"shelf": 2}
    assert ask(order("bob", entry("tea", 1))) == ordered(2)


@pytest.mark.parametrize("close, closed", [(ship, "shipped"),
                                           (cancel, "cancelled")])
@pytest.mark.parametrize("again", [ship, cancel])
def test_order_that_is_not_open_is_refused(ask, close, closed, again):
    ask(receive("tea", "shelf", 1))
    ask(order("ann", entry("tea", 1)))
    ask(close(1))
    # Also after shipping has left too few pieces for another time.
    assert ask(again(1)) == {"error": "not-open", "state": closed}


@pytest.mark.parametrize("command", [ship, cancel])
@pytest.mark.parametrize("number", [0, 2, -1, "1", 1.0, True, None])
def test_ship_and_cancel_refuse_unknown_numbers(ask, command, number):
    ask(order("ann", entry("tea", 1)))
    assert ask(command(number)) == UNKNOWN_ORDER
    assert state(ask, 1) == "open"


def test_undo_takes_back_shipping_and_cancelling(ask):
    ask(receive("tea", "cellar", 1))
    ask(receive("tea", "shelf", 2))
    ask(order("ann", entry("tea", 2)))
    ask(order("bob", entry("tea", 1)))
    ask(ship(1))
    ask(cancel(2))
    assert ask(UNDO) == undone("cancel")
    assert state(ask, 2) == "open"
    assert ask(UNDO) == undone("ship")
    assert state(ask, 1) == "open"
    assert held(ask, "tea") == {"cellar": 1, "shelf": 2}


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def minimum_set(item, count):
    return {"ok": {"item": item, "minimum": count}}


def low(answer, *items):
    return {**answer, "low": list(items)}


def test_taking_below_the_minimum_warns_once(ask):
    ask(receive("tea", "shelf", 7))
    assert ask(minimum(" Tea ", 5)) == minimum_set("tea", 5)
    assert ask(take("tea", "shelf", 2)) == {"ok": {"count": 5}}
    assert ask(take("tea", "shelf", 1)) == low({"ok": {"count": 4}}, "tea")
    assert ask(take("tea", "shelf", 1)) == {"ok": {"count": 3}}
    assert ask(stock("tea"))["ok"]["total"] == 3
    assert "low" not in ask(stock("tea"))


def test_item_that_was_refilled_is_warned_of_again(ask):
    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 5))
    assert "low" in ask(take("tea", "shelf", 1))
    assert "low" not in ask(receive("tea", "cellar", 1))
    assert "low" in ask(take("tea", "shelf", 1))


def test_total_of_all_places_counts(ask):
    ask(receive("tea", "shelf", 3))
    ask(receive("tea", "cellar", 3))
    assert ask(minimum("tea", 6)) == minimum_set("tea", 6)
    assert ask(move("tea", "shelf", "cellar", 3)) == {
        "ok": {"from": 0, "to": 6}}


def test_minimum_itself_warns_only_of_newly_low_items(ask):
    assert ask(minimum("tea", 1)) == low(minimum_set("tea", 1), "tea")
    assert ask(minimum("tea", 2)) == minimum_set("tea", 2)
    assert ask(minimum("tea", 0)) == minimum_set("tea", 0)
    assert ask(minimum("tea", 1000000)) == low(
        minimum_set("tea", 1000000), "tea")


def test_removed_minimum_never_warns(ask):
    ask(receive("tea", "shelf", 2))
    ask(minimum("tea", 2))
    assert ask(minimum("tea", 0)) == minimum_set("tea", 0)
    assert ask(take("tea", "shelf", 2)) == {"ok": {"count": 0}}


def test_ordering_names_all_newly_low_items_sorted(ask):
    names = ["tea", "a1", "a-z"]
    for name in names:
        ask(receive(name, "shelf", 1))
        ask(minimum(name, 1))
    lines = [entry(name, 1) for name in names]
    assert ask(order("ann", *lines))["low"] == ["a-z", "a1", "tea"]
    assert "low" not in ask(ship(1))


def test_undo_takes_back_minimums(ask):
    ask(minimum("tea", 3))
    ask(minimum("tea", 0))
    assert ask(UNDO) == low(undone("minimum"), "tea")
    assert ask(UNDO) == undone("minimum")
    assert ask(receive("tea", "shelf", 1)) == {"ok": {"count": 1}}
    assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_undo_warns_of_items_it_makes_low(ask):
    ask(minimum("tea", 3))
    ask(receive("tea", "shelf", 3))
    assert ask(UNDO) == low(undone("receive"), "tea")


def test_refused_call_does_not_warn(ask):
    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 5))
    lines = [entry("tea", 1), entry("jam", 1)]
    ask(order("ann", *lines))
    assert ask(ship(1)) == {"error": "not-enough", "item": "jam", "have": 0}


@pytest.mark.parametrize("count", [-1, 1000001, 1.0, True, "0", None])
def test_wrong_minimum_is_refused(ask, count):
    assert ask(minimum("tea", count)) == bad_count("count")
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_minimum_checks_item_first(ask):
    assert ask(minimum("?", -1)) == bad_name("item")


def price(item, cents):
    return {"do": "price", "item": item, "price": cents}


def price_set(item, cents):
    return {"ok": {"item": item, "price": cents}}


@pytest.mark.parametrize("cents", [1, 250, 1000000])
def test_price_answers_item_and_price(ask, cents):
    assert ask(price(" Tea ", cents)) == price_set("tea", cents)


def test_show_order_prices_each_line_and_the_whole_order(ask):
    ask(price("tea", 250))
    ask(price("jam", 99))
    ask(order("ann", entry("tea", 1), entry("jam", 3), entry("rice", 4),
              entry("TEA", 1)))
    assert ask(show_order(1)) == {"ok": {
        "order": 1, "customer": "ann", "state": "open",
        "lines": [
            {"item": "tea", "count": 2, "price": 250, "amount": 500},
            {"item": "jam", "count": 3, "price": 99, "amount": 297},
            {"item": "rice", "count": 4, "price": 0, "amount": 0},
        ],
        "amount": 797}}


def test_order_keeps_the_prices_of_when_it_was_made(ask):
    ask(order("ann", entry("tea", 2)))
    ask(price("tea", 250))
    ask(order("bob", entry("tea", 2)))
    ask(price("tea", 300))
    ask(order("cat", entry("tea", 2)))
    assert ask(show_order(1)) == shown(1, "ann", priced("tea", 2))
    assert ask(show_order(2)) == shown(2, "bob", priced("tea", 2, 250))
    assert ask(show_order(3)) == shown(3, "cat", priced("tea", 2, 300))


@pytest.mark.parametrize("close", [ship, cancel])
def test_closed_order_keeps_its_prices(ask, close):
    ask(receive("tea", "shelf", 2))
    ask(price("tea", 250))
    ask(order("ann", entry("tea", 2)))
    ask(close(1))
    ask(price("tea", 300))
    assert ask(show_order(1))["ok"]["amount"] == 500


def test_undo_takes_back_prices_but_not_those_of_orders(ask):
    ask(price("tea", 250))
    ask(price("tea", 300))
    ask(order("ann", entry("tea", 1)))
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == undone("price")
    ask(order("bob", entry("tea", 1)))
    assert ask(show_order(1)) == shown(1, "bob", priced("tea", 1, 250))
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == undone("price")
    ask(order("cat", entry("tea", 1)))
    assert ask(show_order(1)) == shown(1, "cat", priced("tea", 1))
    assert ask(UNDO) == undone("order")
    assert ask(UNDO) == NOTHING_TO_UNDO


@pytest.mark.parametrize("cents", [0, -1, 1000001, 2.5, "250", True, None])
def test_wrong_price_is_refused(ask, cents):
    ask(price("tea", 250))
    assert ask(price("tea", cents)) == bad_count("price")
    ask(order("ann", entry("tea", 1)))
    assert ask(show_order(1))["ok"]["amount"] == 250


def test_price_checks_item_first(ask):
    assert ask(price("?", 0)) == bad_name("item")
    assert ask({"do": "price", "item": "tea"}) == bad_count("price")


def limit(place, count):
    return {"do": "limit", "place": place, "count": count}


def place_full(room, **details):
    return {"error": "place-full", "room": room, **details}


def test_limit_answers_place_and_limit(ask):
    assert ask(limit(" Shelf ", 10)) == {
        "ok": {"place": "shelf", "limit": 10}}


def test_limit_counts_all_items_of_the_place_only(ask):
    ask(limit("shelf", 10))
    ask(receive("tea", "shelf", 4))
    ask(receive("salt", "shelf", 3))
    assert ask(receive("jam", "SHELF", 4)) == place_full(3)
    assert held(ask, "jam") == {}
    assert ask(receive("jam", "shelf", 3)) == {"ok": {"count": 3}}
    assert ask(receive("jam", "shelf", 1)) == place_full(0)
    assert ask(receive("jam", "cellar", 100)) == {"ok": {"count": 100}}


def test_new_limit_replaces_the_old_one(ask):
    ask(limit("shelf", 2))
    ask(limit("shelf", 5))
    assert ask(receive("tea", "shelf", 5)) == {"ok": {"count": 5}}
    ask(limit("shelf", 3))
    assert held(ask, "tea") == {"shelf": 5}
    assert ask(receive("tea", "shelf", 1)) == place_full(0)
    assert ask(take("tea", "shelf", 1)) == {"ok": {"count": 4}}
    assert ask(move("tea", "shelf", "cellar", 1)) == {
        "ok": {"from": 3, "to": 1}}


def test_refused_move_changes_nothing(ask):
    ask(receive("tea", "cellar", 5))
    ask(limit("shelf", 3))
    assert ask(move("tea", "cellar", "shelf", 4)) == place_full(3)
    assert held(ask, "tea") == {"cellar": 5}
    assert ask(UNDO) == undone("limit")


@pytest.mark.parametrize("request_object, answer", [
    (move("tea", "shelf", "shelf", 1), {"error": "same-place"}),
    (move("tea", "cellar", "shelf", 9), not_enough(2)),
    (receive("tea", "shelf", 0), bad_count("count")),
])
def test_other_error_comes_before_place_full(ask, request_object, answer):
    ask(receive("tea", "shelf", 1))
    ask(receive("tea", "cellar", 2))
    ask(limit("shelf", 1))
    assert ask(request_object) == answer


def test_delivery_that_does_not_fit_changes_nothing(ask):
    ask(limit("shelf", 5))
    lines = [entry("tea", 2), entry("jam", 4)]
    assert ask(delivery("shelf", *lines)) == place_full(3, line=2)
    assert held(ask, "tea") == {}
    assert held(ask, "jam") == {}
    assert ask(UNDO) == undone("limit")


def test_wrong_entry_comes_before_place_full(ask):
    ask(limit("shelf", 1))
    answer = ask(delivery("shelf", entry("tea", 2), entry("jam", 0)))
    assert answer == {**bad_count("count"), "line": 2}


def test_undo_is_never_refused_by_a_limit(ask):
    ask(receive("tea", "shelf", 5))
    ask(take("tea", "shelf", 4))
    ask(limit("shelf", 1))
    ask(limit("shelf", 2))
    assert ask(UNDO) == undone("limit")
    assert ask(receive("tea", "shelf", 1)) == place_full(0)
    assert ask(UNDO) == undone("limit")
    ask(limit("shelf", 1))
    assert ask(UNDO) == undone("limit")
    assert ask(UNDO) == undone("take")
    assert held(ask, "tea") == {"shelf": 5}


def test_undo_takes_back_the_first_limit(ask):
    ask(limit("shelf", 1))
    ask(UNDO)
    assert ask(receive("tea", "shelf", 100)) == {"ok": {"count": 100}}


@pytest.mark.parametrize("count", [0, -1, 1000001, 2.5, "5", True, None])
def test_wrong_limit_is_refused(ask, count):
    ask(limit("shelf", 1))
    assert ask(limit("shelf", count)) == bad_count("count")
    assert ask(receive("tea", "shelf", 2)) == place_full(1)


def test_limit_checks_place_first(ask):
    assert ask(limit("?", 0)) == bad_name("place")


def give_back(number, item, count, place="shelf"):
    return {"do": "return", "order": number, "item": item, "count": count,
            "place": place}


def left(count):
    return {"ok": {"left": count}}


def too_many(count):
    return {"error": "too-many", "left": count}


def ship_order(ask, *lines):
    """Stock the lines on the shelf, order them as order 1 and ship it."""
    for line in lines:
        ask(receive(line["item"], "shelf", line["count"]))
    ask(order("ann", *lines))
    ask(ship(1))


def test_return_puts_pieces_into_any_place(ask):
    ship_order(ask, entry("tea", 2))
    assert ask(give_back(1, " TEA ", 1, "Cellar")) == left(1)
    assert held(ask, "tea") == {"cellar": 1}
    assert ask(give_back(1, "tea", 1)) == left(0)
    assert held(ask, "tea") == {"cellar": 1, "shelf": 1}
    assert ask(give_back(1, "tea", 1)) == too_many(0)


def test_return_counts_all_lines_of_the_item(ask):
    ship_order(ask, entry("tea", 2), entry("jam", 1), entry("tea", 3))
    assert ask(give_back(1, "tea", 6)) == too_many(5)
    assert ask(give_back(1, "tea", 4)) == left(1)
    assert ask(give_back(1, "jam", 1)) == left(0)
    assert ask(give_back(1, "salt", 1)) == too_many(0)
    assert held(ask, "salt") == {}


def test_return_leaves_the_order_as_it_was(ask):
    ship_order(ask, entry("tea", 2))
    before = ask(show_order(1))
    ask(give_back(1, "tea", 2))
    assert ask(show_order(1)) == before
    assert before["ok"]["state"] == "shipped"


@pytest.mark.parametrize("number", [2, 0, "1", 1.0, True, None])
def test_return_of_unknown_order(ask, number):
    ship_order(ask, entry("tea", 2))
    assert ask(give_back(number, "tea", 9)) == {"error": "unknown-order"}


@pytest.mark.parametrize("close, state", [(None, "open"),
                                          (cancel, "cancelled")])
def test_return_of_order_not_shipped(ask, close, state):
    ask(order("ann", entry("tea", 2)))
    if close:
        ask(close(1))
    assert ask(give_back(1, "salt", 9)) == {
        "error": "not-shipped", "state": state}
    assert held(ask, "tea") == {}


@pytest.mark.parametrize("fields, answer", [
    ({"item": "?", "count": 0, "place": "?"}, bad_name("item")),
    ({"count": 0, "place": "?"}, bad_count("count")),
    ({"place": "?"}, bad_name("place")),
])
def test_return_checks_fields_before_the_order(ask, fields, answer):
    assert ask({**give_back("x", "tea", 1), **fields}) == answer


def test_return_that_does_not_fit_changes_nothing(ask):
    ship_order(ask, entry("tea", 2))
    ask(limit("shelf", 1))
    assert ask(give_back(1, "tea", 3)) == too_many(2)
    assert ask(give_back(1, "tea", 2)) == place_full(1)
    assert held(ask, "tea") == {}
    assert ask(give_back(1, "tea", 1)) == left(1)


def test_undo_takes_back_a_return(ask):
    ship_order(ask, entry("tea", 2))
    ask(give_back(1, "tea", 1))
    ask(give_back(1, "tea", 1))
    assert ask(UNDO) == undone("return")
    assert held(ask, "tea") == {"shelf": 1}
    assert ask(give_back(1, "tea", 2)) == too_many(1)
    assert ask(UNDO) == undone("return")
    assert held(ask, "tea") == {}
    assert ask(give_back(1, "tea", 2)) == left(0)
    assert ask(UNDO) == undone("return")
    assert ask(UNDO) == undone("ship")


REDO = {"do": "redo"}
NOTHING_TO_REDO = {"error": "nothing-to-redo"}


def redone(command):
    return {"ok": {"redone": command}}


def all_that_is_kept(ask):
    """Return all that the program tells, orders included."""
    return everything(ask), [ask(show_order(number)) for number in (1, 2)]


def test_redo_brings_every_kind_of_change_back_one_by_one(ask):
    changes = [
        price("tea", 250),
        limit("shelf", 20),
        minimum("tea", 2),
        receive("tea", "shelf", 5),
        delivery("cellar", entry("tea", 2), entry("jam", 3)),
        take("jam", "cellar", 1),
        move("tea", "shelf", "cellar", 1),
        order("ann", entry("tea", 6), entry("jam", 1)),
        order("bob", entry("jam", 1)),
        ship(1),
        cancel(2),
        give_back(1, "tea", 4),
    ]
    states = [all_that_is_kept(ask)]
    for change in changes:
        assert "ok" in ask(change)
        states.append(all_that_is_kept(ask))
    for _ in changes:
        ask(UNDO)
    assert all_that_is_kept(ask) == states[0]
    for change, state in zip(changes, states[1:]):
        assert ask(REDO)["ok"]["redone"] == change["do"]
        assert all_that_is_kept(ask) == state
    assert ask(REDO) == NOTHING_TO_REDO
    for change, state in zip(reversed(changes), reversed(states[:-1])):
        assert ask(UNDO)["ok"]["undone"] == change["do"]
        assert all_that_is_kept(ask) == state


def test_redo_without_undo_has_nothing_to_bring_back(ask):
    assert ask(REDO) == NOTHING_TO_REDO
    ask(receive("tea", "shelf", 1))
    assert ask({**REDO, "note": "x"}) == NOTHING_TO_REDO


@pytest.mark.parametrize("change", [
    receive("jam", "shelf", 1), price("tea", 1), limit("shelf", 9),
    minimum("tea", 0), order("ann", entry("tea", 1)),
])
def test_new_change_ends_redo(ask, change):
    ask(receive("tea", "shelf", 2))
    ask(receive("tea", "shelf", 3))
    ask(UNDO)
    assert "ok" in ask(change)
    assert ask(REDO) == NOTHING_TO_REDO


@pytest.mark.parametrize("request_object", [
    stock("tea"), place("shelf"), ITEMS, show_order(1), {"do": "sell"},
    "not json", take("tea", "shelf", 9), receive("tea", "shelf", 0),
    delivery("shelf", entry("tea", 1), entry("tea", 0)), ship(1),
])
def test_redo_survives_questions_and_errors(ask, request_object):
    ask(receive("tea", "shelf", 2))
    ask(UNDO)
    ask(request_object)
    assert ask(REDO) == redone("receive")
    assert held(ask, "tea") == {"shelf": 2}


def test_redo_is_not_stopped_by_a_limit(ask):
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 1))
    ask(UNDO)
    ask(UNDO)
    assert ask(REDO) == redone("receive")
    assert ask(REDO) == redone("limit")
    assert held(ask, "tea") == {"shelf": 5}
    assert ask(receive("tea", "shelf", 1)) == place_full(0)


def test_redo_warns_of_items_it_makes_low(ask):
    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 3))
    ask(take("tea", "shelf", 4))
    ask(UNDO)
    assert ask(REDO) == low(redone("take"), "tea")


def test_ordered_pieces_do_not_count_for_the_warning(ask):
    ask(receive("tea", "shelf", 10))
    ask(minimum("tea", 5))
    assert ask(order("ann", entry("tea", 6))) == low({"ok": {"order": 1}},
                                                     "tea")
    assert "low" not in ask(ship(1))


def test_pieces_of_all_open_orders_and_lines_are_summed(ask):
    ask(receive("tea", "shelf", 10))
    ask(minimum("tea", 5))
    assert "low" not in ask(order("ann", entry("tea", 2), entry("tea", 3)))
    assert "low" in ask(order("bob", entry("tea", 1)))


def test_cancelled_order_no_longer_counts(ask):
    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 5))
    assert "low" in ask(order("ann", entry("tea", 1)))
    assert "low" not in ask(cancel(1))
    assert "low" in ask(take("tea", "shelf", 1))


def test_shipped_order_is_not_counted_twice(ask):
    ask(receive("tea", "shelf", 10))
    ask(order("ann", entry("tea", 4)))
    ask(ship(1))
    assert "low" not in ask(minimum("tea", 6))
    assert "low" in ask(take("tea", "shelf", 1))


def test_minimum_warns_if_more_is_ordered_than_in_stock(ask):
    ask(order("ann", entry("tea", 3)))
    assert ask(minimum("tea", 1)) == low(minimum_set("tea", 1), "tea")
    assert "low" not in ask(receive("tea", "shelf", 3))
    assert "low" not in ask(minimum("tea", 0))
    assert "low" not in ask(order("bob", entry("tea", 9)))


def test_undo_and_redo_of_orders_and_cancelling_warn(ask):
    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 5))
    ask(order("ann", entry("tea", 1)))
    assert "low" not in ask(UNDO)
    assert ask(REDO) == low(redone("order"), "tea")
    ask(cancel(1))
    assert ask(UNDO) == low(undone("cancel"), "tea")


def close_place(source, target):
    return {"do": "close-place", "place": source, "to": target}


def moved(*pieces):
    return {"ok": {"moved": [{"item": item, "count": count}
                             for item, count in pieces]}}


def test_close_place_brings_everything_sorted_by_item(ask):
    for item, count in [("tea", 5), ("a1", 1), ("jam", 2), ("a-z", 3)]:
        ask(receive(item, "cellar", count))
    ask(receive("tea", "shelf", 4))
    assert ask(close_place("cellar", "shelf")) == moved(
        ("a-z", 3), ("a1", 1), ("jam", 2), ("tea", 5))
    assert ask(place("cellar")) == {"ok": []}
    assert held(ask, "tea") == {"shelf": 9}


@pytest.mark.parametrize("request_object, answer", [
    (close_place("cellar", " Cellar "), {"error": "same-place"}),
    (close_place("?", "?"), bad_name("place")),
    (close_place("cellar", 1), bad_name("to")),
    ({"do": "close-place"}, bad_name("place")),
])
def test_close_place_refuses_wrong_places(ask, request_object, answer):
    assert ask(request_object) == answer


def test_close_place_removes_the_limit_for_later_use(ask):
    ask(limit("cellar", 2))
    ask(receive("tea", "cellar", 2))
    ask(close_place("cellar", "shelf"))
    assert ask(receive("tea", "cellar", 9)) == {"ok": {"count": 9}}


def test_close_place_without_pieces_ignores_a_full_target(ask):
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 1))
    ask(limit("cellar", 1))
    assert ask(close_place("cellar", "shelf")) == moved()
    assert ask(receive("tea", "cellar", 9)) == {"ok": {"count": 9}}


@pytest.mark.parametrize("target_limit, room", [(6, 4), (1, 0)])
def test_close_place_that_does_not_fit_changes_nothing(ask, target_limit,
                                                       room):
    ask(receive("jam", "cellar", 3))
    ask(receive("tea", "cellar", 3))
    ask(receive("tea", "shelf", 2))
    ask(limit("shelf", target_limit))
    ask(limit("cellar", 6))
    assert ask(close_place("cellar", "shelf")) == place_full(room)
    assert held(ask, "tea") == {"cellar": 3, "shelf": 2}
    assert held(ask, "jam") == {"cellar": 3}
    assert ask(receive("tea", "cellar", 1)) == place_full(0)


def test_close_place_may_fill_the_target_exactly(ask):
    ask(receive("tea", "cellar", 3))
    ask(limit("shelf", 3))
    assert ask(close_place("cellar", "shelf")) == moved(("tea", 3))


def test_undo_and_redo_of_close_place(ask):
    ask(receive("tea", "cellar", 3))
    ask(limit("cellar", 3))
    ask(close_place("cellar", "shelf"))
    assert ask(UNDO) == undone("close-place")
    assert held(ask, "tea") == {"cellar": 3}
    assert ask(receive("tea", "cellar", 1)) == place_full(0)
    assert ask(UNDO) == undone("limit")
    assert ask(REDO) == redone("limit")
    assert ask(REDO) == redone("close-place")
