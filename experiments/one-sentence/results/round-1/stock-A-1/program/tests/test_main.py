import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "main.py"
sys.path.insert(0, str(ROOT))

from commands import answer  # noqa: E402
from refusal import Refused  # noqa: E402
from shop import Shop  # noqa: E402

UNKNOWN = {"error": "unknown-command"}


def run(*lines):
    """Feed the lines (objects or raw text) to the program, return its answers."""
    text = "".join(
        (line if isinstance(line, str) else json.dumps(line)) + "\n"
        for line in lines
    )
    done = subprocess.run(
        [sys.executable, str(MAIN)],
        input=text, capture_output=True, text=True, check=True, timeout=10,
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def receive(item, place, count):
    return {"do": "receive", "item": item, "place": place, "count": count}


def stock(item):
    return {"do": "stock", "item": item}


def stock_answer(total, *places):
    listed = [{"place": place, "count": count} for place, count in places]
    return {"ok": {"total": total, "places": listed}}


def test_receive_answers_count_at_that_place():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 3),
    )
    assert answers == [{"ok": {"count": n}} for n in (5, 7, 3)]


def test_stock_lists_places_sorted_by_character_codes():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "attic", 1),
        receive("tea", "a-1", 2),
        receive("coffee", "shelf", 9),
        stock("tea"),
    )
    assert answers[-1] == stock_answer(
        8, ("a-1", 2), ("attic", 1), ("shelf", 5))


def test_stock_of_item_without_pieces_is_empty():
    assert run(stock("tea")) == [stock_answer(0)]


def test_place_without_pieces_is_not_listed():
    answers = run(
        receive("tea", "shelf", 1), take("tea", "shelf", 1), stock("tea"))
    assert answers[-1] == stock_answer(0)


def test_undescribed_fields_are_ignored():
    answers = run({"note": "x", **receive("tea", "shelf", 5)})
    assert answers == [{"ok": {"count": 5}}]


@pytest.mark.parametrize("line", [
    {"do": "sell"}, {}, {"do": None}, {"do": ["stock"]},
    [1], "not json", "",
])
def test_unknown_or_missing_command_is_refused(line):
    assert run(line, stock("tea")) == [UNKNOWN, stock_answer(0)]


def test_each_answer_comes_before_the_next_request():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as program:
        for count in (1, 2):
            program.stdin.write(json.dumps(receive("tea", "shelf", 1)) + "\n")
            program.stdin.flush()
            reply = json.loads(program.stdout.readline())
            assert reply == {"ok": {"count": count}}
        program.stdin.close()


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def move(item, source, target, count):
    return {"do": "move", "item": item, "from": source, "to": target,
            "count": count}


def not_enough(have):
    return {"error": "not-enough", "have": have}


def test_take_answers_count_left_at_that_place():
    answers = run(
        receive("tea", "shelf", 5),
        take("tea", "shelf", 2),
        take("tea", "shelf", 3),
        stock("tea"),
    )
    assert answers[1:] == [
        {"ok": {"count": 3}}, {"ok": {"count": 0}}, stock_answer(0)]


def test_move_answers_count_at_both_places():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 1),
        stock("tea"),
    )
    assert answers[1:] == [
        {"ok": {"from": 2, "to": 1}},
        stock_answer(3, ("cellar", 1), ("shelf", 2)),
    ]


@pytest.mark.parametrize("request_line", [
    take("tea", "shelf", 3),
    move("tea", "shelf", "cellar", 3),
])
def test_too_few_pieces_are_refused_and_nothing_changes(request_line):
    answers = run(receive("tea", "shelf", 2), request_line, stock("tea"))
    assert answers[1:] == [not_enough(2), stock_answer(2, ("shelf", 2))]


@pytest.mark.parametrize("request_line", [
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
])
def test_missing_pieces_are_reported_as_zero(request_line):
    assert run(request_line, stock("tea")) == [not_enough(0), stock_answer(0)]


@pytest.mark.parametrize("count", [1, 9])
def test_move_to_the_same_place_is_refused(count):
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "shelf", count),
        stock("tea"),
    )
    assert answers[1:] == [
        {"error": "same-place"}, stock_answer(2, ("shelf", 2))]


def bad_name(field):
    return {"error": "bad-name", "field": field}


def test_spellings_of_a_name_mean_the_same_and_are_shown_normalized():
    answers = run(
        receive("Tea", " Shelf", 5),
        receive(" tea", "SHELF  ", 2),
        take("TEA", "shelf", 1),
        move("tEa ", "sHeLf", " Cellar ", 2),
        stock("  TEA"),
    )
    assert answers == [
        {"ok": {"count": 5}},
        {"ok": {"count": 7}},
        {"ok": {"count": 6}},
        {"ok": {"from": 4, "to": 2}},
        stock_answer(6, ("cellar", 2), ("shelf", 4)),
    ]


def test_move_to_another_spelling_of_the_same_place_is_refused():
    answers = run(move("tea", "shelf", " SHELF", 1))
    assert answers == [{"error": "same-place"}]


@pytest.mark.parametrize("name", ["a", "a" * 20, "x-9-", "   " + "a" * 20 + " "])
def test_names_at_the_limits_are_accepted(name):
    answers = run(receive(name, "shelf", 1), stock(name))
    assert answers == [{"ok": {"count": 1}}, stock_answer(1, ("shelf", 1))]


@pytest.mark.parametrize("name", [
    "", "   ", "a" * 21, "1tea", "-tea", "green tea", "tea_1", "tea.",
    "\ttea", "tea\n", "\u00a0tea", "th\u00e9", "\u212a", "\u0130",
    "a\u0661", None, 5, True, ["tea"], {"name": "tea"},
])
def test_bad_names_are_refused(name):
    assert run(stock(name)) == [bad_name("item")]


@pytest.mark.parametrize("request_line, fields", [
    (receive("tea", "shelf", 1), ["item", "place"]),
    (take("tea", "shelf", 1), ["item", "place"]),
    (move("tea", "shelf", "cellar", 1), ["item", "from", "to"]),
    (stock("tea"), ["item"]),
])
def test_first_wrong_name_is_reported_whether_bad_or_missing(
        request_line, fields):
    for position, field in enumerate(fields):
        later_wrong = {**request_line, **dict.fromkeys(fields[position:], "?")}
        missing = {k: v for k, v in request_line.items() if k != field}
        assert run(later_wrong, missing) == [bad_name(field)] * 2


def test_bad_name_is_reported_before_same_place_and_changes_nothing():
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "?", "?", 1),
        move("tea", "shelf", "?", 1),
        stock("tea"),
    )
    assert answers[1:] == [
        bad_name("from"), bad_name("to"), stock_answer(2, ("shelf", 2))]


def test_command_is_not_treated_as_a_name():
    lines = [{"do": do, "item": "tea"} for do in ("STOCK", " stock")]
    assert run(*lines) == [UNKNOWN, UNKNOWN]


def bad_count(field):
    return {"error": "bad-count", "field": field}


COUNTED = [
    receive("tea", "shelf", 1),
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
]


@pytest.mark.parametrize("request_line", COUNTED)
@pytest.mark.parametrize("count", [
    0, -1, 1000001, 10**30, 5.0, 1.5, "5", True, False, None, [5], {"n": 5},
])
def test_wrong_amount_is_refused_and_changes_nothing(request_line, count):
    answers = run(
        receive("tea", "shelf", 2),
        {**request_line, "count": count},
        stock("tea"),
    )
    assert answers[1:] == [bad_count("count"), stock_answer(2, ("shelf", 2))]


@pytest.mark.parametrize("request_line", COUNTED)
def test_missing_amount_is_refused(request_line):
    missing = {k: v for k, v in request_line.items() if k != "count"}
    assert run(missing) == [bad_count("count")]


@pytest.mark.parametrize("number", [
    "5e0", "1E2", "-0", "1e400", "NaN", "Infinity", "9" * 5000,
], ids=lambda number: number[:10])
def test_amount_is_judged_as_written(number):
    line = json.dumps(receive("tea", "shelf", "N")).replace('"N"', number)
    assert run(line) == [bad_count("count")]


def test_amounts_at_the_bounds_are_accepted():
    answers = run(
        receive("tea", "shelf", 1000000),
        move("tea", "shelf", "cellar", 1000000),
        take("tea", "cellar", 1),
    )
    assert answers == [
        {"ok": {"count": 1000000}},
        {"ok": {"from": 0, "to": 1000000}},
        {"ok": {"count": 999999}},
    ]


@pytest.mark.parametrize("request_line, field", [
    (receive("?", "shelf", 0), "item"),
    (receive("tea", "?", 0), "place"),
    (take("tea", "?", 0), "place"),
    (move("tea", "?", "cellar", 0), "from"),
    (move("tea", "shelf", "?", 0), "to"),
])
def test_wrong_name_listed_before_wrong_amount_is_reported(
        request_line, field):
    assert run(request_line) == [bad_name(field)]


def test_wrong_amount_is_reported_before_same_place():
    assert run(move("tea", "shelf", "shelf", 0)) == [bad_count("count")]


def place(name):
    return {"do": "place", "place": name}


ITEMS = {"do": "items"}


def listed(key, *entries):
    return {"ok": [{"item": item, key: number} for item, number in entries]}


def test_place_and_items_list_counts_sorted_by_item():
    answers = run(
        receive("tea", "shelf", 2),
        receive("coffee", "shelf", 4),
        receive("tea", "cellar", 1),
        receive("a1", "cellar", 1),
        receive("a-b", "cellar", 1),
        place("shelf"),
        place("cellar"),
        ITEMS,
    )
    assert answers[-3:] == [
        listed("count", ("coffee", 4), ("tea", 2)),
        listed("count", ("a-b", 1), ("a1", 1), ("tea", 1)),
        listed("total", ("a-b", 1), ("a1", 1), ("coffee", 4), ("tea", 3)),
    ]


def test_lists_are_empty_without_pieces():
    answers = run(
        place("attic"),
        ITEMS,
        take("coffee", "shelf", 1),
        receive("tea", "shelf", 1),
        take("tea", "shelf", 1),
        place("shelf"),
        ITEMS,
    )
    empty = {"ok": []}
    assert answers[:2] == [empty, empty]
    assert answers[-2:] == [empty, empty]


def test_moved_pieces_are_listed_at_the_new_place_only():
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "cellar", 2),
        place("shelf"),
        place(" CELLAR "),
        ITEMS,
    )
    assert answers[-3:] == [
        {"ok": []}, listed("count", ("tea", 2)), listed("total", ("tea", 2))]


@pytest.mark.parametrize("request_line", [
    {"do": "place"}, place("?"), place(None),
])
def test_wrong_or_missing_place_name_is_refused(request_line):
    assert run(request_line) == [bad_name("place")]


UNDO = {"do": "undo"}
NOTHING_TO_UNDO = {"error": "nothing-to-undo"}


def undone(command):
    return {"ok": {"undone": command}}


def test_undo_takes_back_one_change_after_another_to_the_start():
    looks = [stock("tea"), place("shelf"), place("cellar"), ITEMS]
    changes = [
        receive("tea", "shelf", 5),
        take("tea", "shelf", 2),
        move("tea", "shelf", "cellar", 3),
        receive("coffee", "cellar", 1),
    ]
    lines = list(looks)
    for change in changes:
        lines += [change, *looks]
    for _ in changes:
        lines += [UNDO, *looks]
    answers = run(*lines, UNDO)

    size = len(looks) + 1
    states = [answers[:len(looks)]]
    for number in range(len(changes)):
        start = len(looks) + number * size
        states.append(answers[start + 1:start + size])
    for number, change in enumerate(reversed(changes)):
        start = len(looks) + (len(changes) + number) * size
        assert answers[start] == undone(change["do"])
        assert answers[start + 1:start + size] == states[-2 - number]
    assert answers[-1] == NOTHING_TO_UNDO


@pytest.mark.parametrize("not_a_change", [
    stock("tea"), place("shelf"), ITEMS, {"do": "sell"}, "not json",
    take("tea", "shelf", 9), move("tea", "shelf", "shelf", 1),
    receive("?", "shelf", 1), receive("tea", "shelf", 0),
])
def test_undo_passes_over_what_is_not_a_change(not_a_change):
    answers = run(
        receive("tea", "shelf", 2), not_a_change, UNDO, stock("tea"), UNDO)
    assert answers[-3:] == [
        undone("receive"), stock_answer(0), NOTHING_TO_UNDO]


def test_undo_is_not_itself_taken_back():
    answers = run(
        UNDO,
        receive("tea", "shelf", 1),
        receive("tea", "shelf", 2),
        UNDO,
        receive("tea", "shelf", 4),
        UNDO,
        UNDO,
        UNDO,
        stock("tea"),
    )
    assert answers[0] == NOTHING_TO_UNDO
    assert answers[-4:] == [
        undone("receive"), undone("receive"), NOTHING_TO_UNDO,
        stock_answer(0)]


def test_undo_has_no_limit():
    count = 2000
    answers = run(*[receive("tea", "shelf", 1)] * count,
                  *[UNDO] * (count + 1), stock("tea"))
    assert answers[count:] == [
        *[undone("receive")] * count, NOTHING_TO_UNDO, stock_answer(0)]


def delivery(place_name, *lines):
    entries = [{"item": item, "count": count} for item, count in lines]
    return {"do": "delivery", "place": place_name, "lines": entries}


def pieces(number):
    return {"ok": {"pieces": number}}


def test_delivery_receives_every_line_at_the_place():
    answers = run(
        receive("tea", "shelf", 1),
        delivery(" Shelf", ("tea", 5), ("jam", 2), ("TEA", 3)),
        place("shelf"),
    )
    assert answers[1:] == [
        pieces(10), listed("count", ("jam", 2), ("tea", 9))]


def test_delivery_is_one_change_for_undo():
    answers = run(
        receive("tea", "shelf", 1),
        delivery("shelf", ("tea", 5), ("jam", 2), ("tea", 3)),
        UNDO,
        place("shelf"),
    )
    assert answers[2:] == [
        undone("delivery"), listed("count", ("tea", 1))]


@pytest.mark.parametrize("lines", [
    [], {}, {"item": "tea", "count": 1}, "tea", "", 0, 5, True, None,
])
def test_what_is_no_filled_list_is_refused(lines):
    request_line = {**delivery("shelf"), "lines": lines}
    missing = {"do": "delivery", "place": "shelf"}
    bad_list = {"error": "bad-list", "field": "lines"}
    assert run(request_line, missing, UNDO) == [
        bad_list, bad_list, NOTHING_TO_UNDO]


@pytest.mark.parametrize("entry, error", [
    ({"item": "?", "count": 0}, bad_name("item")),
    ({"count": 1}, bad_name("item")),
    ({"item": "tea"}, bad_count("count")),
    ({"item": "tea", "count": "1"}, bad_count("count")),
    ({}, bad_name("item")),
    (None, bad_name("item")),
    (["tea", 1], bad_name("item")),
    ("tea", bad_name("item")),
])
def test_first_wrong_entry_is_reported_with_its_line(entry, error):
    request_line = delivery("shelf", ("tea", 1))
    request_line["lines"] += [entry, {}]
    answers = run(request_line, ITEMS, UNDO)
    assert answers == [{**error, "line": 2}, {"ok": []}, NOTHING_TO_UNDO]


def test_place_is_checked_before_the_list_and_its_entries():
    answers = run(
        {"do": "delivery", "place": "?", "lines": []},
        delivery("?", ("?", 0)),
    )
    assert answers == [bad_name("place")] * 2


def test_error_of_a_later_entry_takes_back_the_earlier_ones(monkeypatch):
    # No delivery line can fail once its fields are right, so one is made to.
    shop = Shop()
    add = shop.stock.add

    def add_all_but_jam(item, place_name, count):
        if item == "jam":
            raise Refused("full")
        return add(item, place_name, count)

    monkeypatch.setattr(shop.stock, "add", add_all_but_jam)
    request_line = delivery("shelf", ("tea", 5), ("jam", 1))
    assert answer(shop, json.dumps(request_line)) == {
        "error": "full", "line": 2}
    assert shop.stock.totals() == []
    assert answer(shop, json.dumps(UNDO)) == NOTHING_TO_UNDO


def order(customer, *lines):
    entries = [{"item": item, "count": count} for item, count in lines]
    return {"do": "order", "customer": customer, "lines": entries}


def show_order(number):
    return {"do": "show-order", "order": number}


def ordered(number):
    return {"ok": {"order": number}}


def priced_line(item, count, price=0):
    return {"item": item, "count": count, "price": price,
            "amount": count * price}


def shown(number, customer, *lines):
    """The answer for an open order of (item, count[, price]) lines."""
    entries = [priced_line(*line) for line in lines]
    return {"ok": {"order": number, "customer": customer, "state": "open",
                   "lines": entries,
                   "amount": sum(entry["amount"] for entry in entries)}}


UNKNOWN_ORDER = {"error": "unknown-order"}


def test_orders_are_numbered_and_shown():
    answers = run(
        order(" Ann", ("tea", 2)),
        order("bob", ("jam", 1)),
        show_order(1),
        show_order(2),
    )
    assert answers == [
        ordered(1), ordered(2),
        shown(1, "ann", ("tea", 2)), shown(2, "bob", ("jam", 1))]


def test_lines_of_one_item_are_joined_where_the_first_stands():
    answers = run(
        order("ann", ("tea", 1000000), ("jam", 2), (" TEA", 1000000),
              ("ale", 1)),
        show_order(1),
    )
    assert answers[-1] == shown(
        1, "ann", ("tea", 2000000), ("jam", 2), ("ale", 1))


def test_order_leaves_the_stock_and_may_exceed_it():
    answers = run(
        receive("tea", "shelf", 1), order("ann", ("tea", 5)), stock("tea"))
    assert answers[1:] == [ordered(1), stock_answer(1, ("shelf", 1))]


def test_undo_takes_back_an_order_and_frees_its_number():
    answers = run(
        order("ann", ("tea", 1)),
        order("bob", ("tea", 1)),
        UNDO,
        show_order(2),
        show_order(1),
        order("cid", ("jam", 1)),
        show_order(2),
    )
    assert answers[2:] == [
        undone("order"), UNKNOWN_ORDER, shown(1, "ann", ("tea", 1)),
        ordered(2), shown(2, "cid", ("jam", 1))]


def test_show_order_is_not_a_change():
    answers = run(order("ann", ("tea", 1)), show_order(1), UNDO, UNDO)
    assert answers[-2:] == [undone("order"), NOTHING_TO_UNDO]


@pytest.mark.parametrize("number", [
    0, 2, -1, "1", 1.0, True, False, None, [1], {"order": 1}, 10**200,
])
def test_what_is_no_number_of_an_order_is_unknown(number):
    answers = run(order("ann", ("tea", 1)), show_order(number))
    assert answers[-1] == UNKNOWN_ORDER


def test_missing_order_number_is_unknown():
    answers = run(order("ann", ("tea", 1)), {"do": "show-order"})
    assert answers[-1] == UNKNOWN_ORDER


@pytest.mark.parametrize("request_line, error", [
    (order("?"), bad_name("customer")),
    ({"do": "order"}, bad_name("customer")),
    (order("ann"), {"error": "bad-list", "field": "lines"}),
    (order("ann", ("tea", 1), ("?", 0)), {**bad_name("item"), "line": 2}),
    (order("ann", ("tea", 0)), {**bad_count("count"), "line": 1}),
])
def test_wrong_order_is_refused_and_not_kept(request_line, error):
    answers = run(request_line, show_order(1), UNDO)
    assert answers == [error, UNKNOWN_ORDER, NOTHING_TO_UNDO]


def ship(number):
    return {"do": "ship", "order": number}


def cancel(number):
    return {"do": "cancel", "order": number}


def taken(*entries):
    return {"ok": {"taken": [
        {"item": item, "place": name, "count": count}
        for item, name, count in entries]}}


def state_of(answer_of_show_order):
    return answer_of_show_order["ok"]["state"]


def test_ship_takes_line_by_line_emptying_places():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "cellar", 1),
        receive("tea", "a1", 1),
        receive("tea", "a-b", 1),
        receive("jam", "shelf", 2),
        order("ann", ("tea", 3), ("jam", 2), ("tea", 1)),
        ship(1),
        stock("tea"),
        stock("jam"),
        show_order(1),
    )
    assert answers[-4] == taken(
        ("tea", "a-b", 1), ("tea", "a1", 1), ("tea", "cellar", 1),
        ("tea", "shelf", 1), ("jam", "shelf", 2))
    assert answers[-3:-1] == [stock_answer(4, ("shelf", 4)), stock_answer(0)]
    assert state_of(answers[-1]) == "shipped"


def test_ship_takes_from_the_place_with_the_fewest_pieces_first():
    answers = run(
        receive("tea", "cellar", 5),
        receive("tea", "shelf", 2),
        order("ann", ("tea", 3)),
        ship(1),
        stock("tea"),
    )
    assert answers[-2:] == [
        taken(("tea", "shelf", 2), ("tea", "cellar", 1)),
        stock_answer(4, ("cellar", 4))]


def test_ship_sorts_places_holding_equally_many_by_character_codes():
    # "-" comes before the digits, and the digits before the letters.
    answers = run(
        receive("tea", "ab", 2),
        receive("tea", "a1", 2),
        receive("tea", "a-b", 2),
        receive("tea", "z", 1),
        order("ann", ("tea", 7)),
        ship(1),
    )
    assert answers[-1] == taken(
        ("tea", "z", 1), ("tea", "a-b", 2), ("tea", "a1", 2),
        ("tea", "ab", 2))


def test_ship_compares_the_pieces_of_the_lines_item_only():
    answers = run(
        receive("tea", "cellar", 2),
        receive("tea", "shelf", 3),
        receive("jam", "cellar", 9),
        receive("jam", "shelf", 1),
        order("ann", ("tea", 1), ("jam", 2)),
        ship(1),
    )
    assert answers[-1] == taken(
        ("tea", "cellar", 1), ("jam", "shelf", 1), ("jam", "cellar", 1))


def test_ship_leaves_places_it_does_not_need():
    answers = run(
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 2),
        order("ann", ("tea", 2)),
        ship(1),
        stock("tea"),
    )
    assert answers[-2:] == [
        taken(("tea", "cellar", 2)), stock_answer(2, ("shelf", 2))]


def test_ship_reports_the_first_short_line_and_changes_nothing():
    answers = run(
        receive("ale", "shelf", 5),
        receive("tea", "shelf", 1),
        receive("tea", "cellar", 1),
        order("ann", ("ale", 5), ("tea", 3), ("jam", 1)),
        ship(1),
        stock("ale"),
        show_order(1),
        UNDO,
        show_order(1),
    )
    assert answers[4:6] == [
        {"error": "not-enough", "item": "tea", "have": 2},
        stock_answer(5, ("shelf", 5))]
    assert state_of(answers[6]) == "open"
    assert answers[7:] == [undone("order"), UNKNOWN_ORDER]


def test_cancel_keeps_the_order_and_the_stock():
    answers = run(
        receive("tea", "shelf", 1),
        order("ann", ("tea", 1)),
        cancel(1),
        stock("tea"),
        show_order(1),
        order("bob", ("tea", 1)),
    )
    assert answers[2:4] == [ordered(1), stock_answer(1, ("shelf", 1))]
    assert state_of(answers[4]) == "cancelled"
    assert answers[5] == ordered(2)


@pytest.mark.parametrize("close, state", [
    (ship, "shipped"), (cancel, "cancelled")])
@pytest.mark.parametrize("again", [ship, cancel])
def test_order_that_is_not_open_is_refused(close, state, again):
    # The stock is empty by then: the state is judged before the amounts.
    answers = run(
        receive("tea", "shelf", 1), order("ann", ("tea", 1)),
        close(1), again(1))
    assert answers[-1] == {"error": "not-open", "state": state}


@pytest.mark.parametrize("command", [ship, cancel])
@pytest.mark.parametrize("number", [0, 2, "1", 1.0, True, None, [1]])
def test_ship_and_cancel_refuse_unknown_numbers(command, number):
    missing = {"do": command(1)["do"]}
    answers = run(order("ann", ("tea", 1)), command(number), missing)
    assert answers[1:] == [UNKNOWN_ORDER] * 2


@pytest.mark.parametrize("close", [ship, cancel])
def test_undo_reopens_the_order_and_restores_the_stock(close):
    answers = run(
        receive("tea", "shelf", 1),
        receive("tea", "cellar", 1),
        order("ann", ("tea", 2)),
        close(1),
        UNDO,
        stock("tea"),
        show_order(1),
    )
    assert answers[-3:-1] == [
        undone(close(1)["do"]),
        stock_answer(2, ("cellar", 1), ("shelf", 1))]
    assert state_of(answers[-1]) == "open"


def minimum(item, count):
    return {"do": "minimum", "item": item, "count": count}


def minimum_set(item, count):
    return {"ok": {"item": item, "minimum": count}}


def low(answer_line, *items):
    return {**answer_line, "low": list(items)}


def test_minimum_warns_when_an_item_becomes_low():
    answers = run(
        receive("tea", "shelf", 7),
        minimum(" TEA", 5),
        take("tea", "shelf", 2),
        take("tea", "shelf", 1),
        take("tea", "shelf", 1),
    )
    assert answers[1:] == [
        minimum_set("tea", 5),
        {"ok": {"count": 5}},
        low({"ok": {"count": 4}}, "tea"),
        {"ok": {"count": 3}},
    ]


def test_item_is_warned_of_again_after_it_has_recovered():
    answers = run(
        minimum("tea", 2),
        receive("tea", "shelf", 2),
        take("tea", "shelf", 1),
    )
    assert answers == [
        low(minimum_set("tea", 2), "tea"),
        {"ok": {"count": 2}},
        low({"ok": {"count": 1}}, "tea"),
    ]


def test_total_of_all_places_counts():
    answers = run(
        receive("tea", "shelf", 3),
        receive("tea", "cellar", 2),
        minimum("tea", 5),
        move("tea", "shelf", "attic", 3),
    )
    assert answers[-2:] == [
        minimum_set("tea", 5), {"ok": {"from": 0, "to": 3}}]


def test_removed_minimum_never_warns():
    answers = run(
        receive("tea", "shelf", 1),
        minimum("tea", 1),
        minimum("tea", 0),
        take("tea", "shelf", 1),
    )
    assert answers[-2:] == [minimum_set("tea", 0), {"ok": {"count": 0}}]


def test_order_names_all_newly_low_items_sorted_and_ship_none():
    answers = run(
        receive("tea", "shelf", 1),
        receive("a1", "shelf", 1),
        receive("a-b", "shelf", 1),
        minimum("tea", 1),
        minimum("a1", 1),
        minimum("a-b", 1),
        minimum("jam", 1),
        order("ann", ("tea", 1), ("a1", 1), ("a-b", 1)),
        ship(1),
    )
    assert answers[-3] == low(minimum_set("jam", 1), "jam")
    assert answers[-2] == low(ordered(1), "a-b", "a1", "tea")
    assert answers[-1] == taken(
        ("tea", "shelf", 1), ("a1", "shelf", 1), ("a-b", "shelf", 1))


def test_undo_of_a_receipt_warns():
    answers = run(minimum("tea", 1), receive("tea", "shelf", 1), UNDO)
    assert answers[-1] == low(undone("receive"), "tea")


def test_undo_restores_the_earlier_minimum_and_warns():
    answers = run(
        receive("tea", "shelf", 3),
        minimum("tea", 5),
        minimum("tea", 2),
        UNDO,
        UNDO,
        take("tea", "shelf", 3),
    )
    assert answers[-3:] == [
        low(undone("minimum"), "tea"),
        undone("minimum"),
        {"ok": {"count": 0}},
    ]


def test_answers_that_only_read_never_warn():
    answers = run(minimum("tea", 1), stock("tea"), ITEMS)
    assert answers[1:] == [stock_answer(0), {"ok": []}]


@pytest.mark.parametrize("request_line, error", [
    (minimum("?", -1), bad_name("item")),
    (minimum("tea", -1), bad_count("count")),
    (minimum("tea", 1000001), bad_count("count")),
    (minimum("tea", False), bad_count("count")),
    ({"do": "minimum", "item": "tea"}, bad_count("count")),
])
def test_wrong_minimum_is_refused(request_line, error):
    assert run(request_line, UNDO) == [error, NOTHING_TO_UNDO]


def test_minimum_at_the_upper_bound_is_accepted():
    assert run(minimum("tea", 1000000)) == [
        low(minimum_set("tea", 1000000), "tea")]


def price(item, cents):
    return {"do": "price", "item": item, "price": cents}


def price_set(item, cents):
    return {"ok": {"item": item, "price": cents}}


def test_price_answers_item_and_price():
    answers = run(price(" Tea", 250), price("tea", 300))
    assert answers == [price_set("tea", 250), price_set("tea", 300)]


def test_show_order_shows_prices_and_amounts():
    answers = run(
        price("tea", 250),
        price("jam", 400),
        order("ann", ("tea", 1), ("jam", 3), ("ale", 2), ("TEA", 1)),
        show_order(1),
    )
    assert answers[-1] == {"ok": {
        "order": 1, "customer": "ann", "state": "open",
        "lines": [
            {"item": "tea", "count": 2, "price": 250, "amount": 500},
            {"item": "jam", "count": 3, "price": 400, "amount": 1200},
            {"item": "ale", "count": 2, "price": 0, "amount": 0},
        ],
        "amount": 1700,
    }}


def test_order_keeps_the_prices_of_when_it_was_made():
    answers = run(
        price("tea", 250),
        order("ann", ("tea", 2), ("jam", 1)),
        price("tea", 300),
        price("jam", 400),
        order("bob", ("tea", 2)),
        show_order(1),
        show_order(2),
    )
    assert answers[-2:] == [
        shown(1, "ann", ("tea", 2, 250), ("jam", 1, 0)),
        shown(2, "bob", ("tea", 2, 300))]


@pytest.mark.parametrize("close, state", [
    (ship, "shipped"), (cancel, "cancelled")])
def test_closed_order_keeps_its_prices(close, state):
    answers = run(
        receive("tea", "shelf", 1),
        price("tea", 250),
        order("ann", ("tea", 1)),
        close(1),
        price("tea", 300),
        show_order(1),
    )
    expected = shown(1, "ann", ("tea", 1, 250))
    expected["ok"]["state"] = state
    assert answers[-1] == expected


def test_undo_restores_the_earlier_price():
    answers = run(
        price("tea", 250),
        price("tea", 300),
        UNDO,
        order("ann", ("tea", 1)),
        show_order(1),
        UNDO,
        UNDO,
        order("bob", ("tea", 1)),
        show_order(1),
    )
    assert answers[2] == undone("price")
    assert answers[4] == shown(1, "ann", ("tea", 1, 250))
    assert answers[6] == undone("price")
    assert answers[-1] == shown(1, "bob", ("tea", 1))


@pytest.mark.parametrize("cents", [1, 1000000])
def test_prices_at_the_bounds_are_accepted(cents):
    assert run(price("tea", cents)) == [price_set("tea", cents)]


@pytest.mark.parametrize("request_line, error", [
    (price("?", 0), bad_name("item")),
    (price("tea", 0), bad_count("price")),
    (price("tea", -1), bad_count("price")),
    (price("tea", 1000001), bad_count("price")),
    (price("tea", 2.5), bad_count("price")),
    (price("tea", "250"), bad_count("price")),
    (price("tea", True), bad_count("price")),
    ({"do": "price", "item": "tea"}, bad_count("price")),
])
def test_wrong_price_is_refused(request_line, error):
    assert run(request_line, UNDO) == [error, NOTHING_TO_UNDO]


def limit(place_name, count):
    return {"do": "limit", "place": place_name, "count": count}


def limit_set(place_name, count):
    return {"ok": {"place": place_name, "limit": count}}


def place_full(room):
    return {"error": "place-full", "room": room}


def test_limit_answers_place_and_limit():
    answers = run(limit(" Shelf", 10), limit("shelf", 1000000))
    assert answers == [limit_set("shelf", 10), limit_set("shelf", 1000000)]


def test_all_items_together_fill_a_place_up_to_its_limit():
    answers = run(
        limit("shelf", 10),
        receive("tea", "shelf", 4),
        receive("jam", "shelf", 3),
        receive("tea", "shelf", 4),
        receive("ale", "shelf", 3),
        receive("ale", "shelf", 1),
        receive("tea", "cellar", 100),
        place("shelf"),
    )
    assert answers[3:] == [
        place_full(3),
        {"ok": {"count": 3}},
        place_full(0),
        {"ok": {"count": 100}},
        listed("count", ("ale", 3), ("jam", 3), ("tea", 4)),
    ]


def test_taken_pieces_make_room():
    answers = run(
        limit("shelf", 2),
        receive("tea", "shelf", 2),
        take("tea", "shelf", 1),
        receive("jam", "shelf", 1),
    )
    assert answers[-1] == {"ok": {"count": 1}}


def test_new_limit_replaces_the_old_one():
    answers = run(
        limit("shelf", 1),
        limit("shelf", 3),
        receive("tea", "shelf", 3),
        limit("shelf", 2),
        receive("tea", "shelf", 1),
        stock("tea"),
        take("tea", "shelf", 1),
    )
    assert answers[2:] == [
        {"ok": {"count": 3}},
        limit_set("shelf", 2),
        place_full(0),
        stock_answer(3, ("shelf", 3)),
        {"ok": {"count": 2}},
    ]


def test_refused_move_changes_nothing():
    answers = run(
        receive("tea", "cellar", 5),
        limit("shelf", 3),
        move("tea", "cellar", "shelf", 4),
        stock("tea"),
        move("tea", "cellar", "shelf", 3),
        UNDO,
        UNDO,
    )
    assert answers[2:] == [
        place_full(3),
        stock_answer(5, ("cellar", 5)),
        {"ok": {"from": 2, "to": 3}},
        undone("move"),
        undone("limit"),
    ]


def test_move_out_of_an_overfull_place_is_allowed():
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 1),
        move("tea", "shelf", "cellar", 1),
    )
    assert answers[-1] == {"ok": {"from": 4, "to": 1}}


def test_delivery_that_does_not_fit_is_refused_as_a_whole():
    answers = run(
        receive("ale", "shelf", 2),
        limit("shelf", 10),
        delivery("shelf", ("tea", 5), ("jam", 4)),
        place("shelf"),
        UNDO,
        UNDO,
        UNDO,
    )
    assert answers[2:] == [
        {**place_full(3), "line": 2},
        listed("count", ("ale", 2)),
        undone("limit"),
        undone("receive"),
        NOTHING_TO_UNDO,
    ]


@pytest.mark.parametrize("request_line, error", [
    (move("tea", "cellar", "shelf", 2), not_enough(1)),
    (delivery("shelf", ("tea", 2), ("?", 1)), {**bad_name("item"), "line": 2}),
    (receive("tea", "shelf", 0), bad_count("count")),
])
def test_other_errors_come_before_a_full_place(request_line, error):
    answers = run(
        receive("tea", "cellar", 1), limit("shelf", 1),
        receive("jam", "shelf", 1), request_line)
    assert answers[-1] == error


def test_undo_is_never_refused_and_restores_the_earlier_limit():
    answers = run(
        receive("tea", "shelf", 5),
        take("tea", "shelf", 4),
        limit("shelf", 9),
        limit("shelf", 1),
        UNDO,
        receive("jam", "shelf", 9),
        UNDO,
        UNDO,
        receive("jam", "shelf", 9),
        UNDO,
        limit("shelf", 1),
        UNDO,
        UNDO,
        stock("tea"),
    )
    assert answers[4:] == [
        undone("limit"),
        place_full(8),
        undone("limit"),
        undone("take"),
        {"ok": {"count": 9}},
        undone("receive"),
        limit_set("shelf", 1),
        undone("limit"),
        undone("receive"),
        stock_answer(0),
    ]


def test_undo_may_put_back_more_than_a_limit_allows():
    # Through the requests an older limit is back before an older take is
    # undone, so the limit is set here without a change of its own.
    shop = Shop()
    for request_line in (receive("tea", "shelf", 5), take("tea", "shelf", 5)):
        answer(shop, json.dumps(request_line))
    shop.stock.set_limit("shelf", 1)
    assert answer(shop, json.dumps(UNDO)) == undone("take")
    assert shop.stock.total("tea") == 5


@pytest.mark.parametrize("request_line, error", [
    (limit("?", 0), bad_name("place")),
    (limit("shelf", 0), bad_count("count")),
    (limit("shelf", 1000001), bad_count("count")),
    (limit("shelf", True), bad_count("count")),
    ({"do": "limit", "place": "shelf"}, bad_count("count")),
])
def test_wrong_limit_is_refused(request_line, error):
    assert run(request_line, UNDO) == [error, NOTHING_TO_UNDO]


def give_back(number, item, count, place_name="shelf"):
    return {"do": "return", "order": number, "item": item, "count": count,
            "place": place_name}


def left(count):
    return {"ok": {"left": count}}


def too_many(count):
    return {"error": "too-many", "left": count}


def shipped_tea(count):
    """Return the requests that ship order 1 of tea and leave no stock."""
    return (receive("tea", "cellar", count), order("ann", ("tea", count)),
            ship(1))


def test_return_puts_pieces_into_any_place_and_answers_what_is_left():
    answers = run(
        *shipped_tea(3),
        give_back(1, " TEA ", 1, " Shelf "),
        give_back(1, "tea", 2, "attic"),
        give_back(1, "tea", 1),
        stock("tea"),
    )
    assert answers[3:] == [
        left(2),
        left(0),
        too_many(0),
        stock_answer(3, ("attic", 2), ("shelf", 1)),
    ]


def test_return_is_limited_to_what_this_order_has_of_the_item():
    answers = run(
        receive("tea", "cellar", 5),
        order("ann", ("tea", 1), ("tea", 1)),
        order("bob", ("tea", 3)),
        ship(1),
        ship(2),
        give_back(1, "tea", 3),
        give_back(1, "jam", 1),
        give_back(1, "tea", 2),
        give_back(2, "tea", 3),
    )
    assert answers[5:] == [too_many(2), too_many(0), left(0), left(0)]


def test_returned_order_is_shown_as_before():
    answers = run(
        price("tea", 5), *shipped_tea(2), show_order(1),
        give_back(1, "tea", 2), show_order(1))
    assert answers[-1] == answers[-3]
    assert state_of(answers[-1]) == "shipped"


@pytest.mark.parametrize("close, state", [((), "open"),
                                          ((cancel(1),), "cancelled")])
def test_return_of_an_order_that_is_not_shipped_is_refused(close, state):
    answers = run(
        order("ann", ("tea", 1)), *close, give_back(1, "jam", 9), stock("jam"))
    assert answers[-2:] == [
        {"error": "not-shipped", "state": state}, stock_answer(0)]


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None])
def test_return_of_an_unknown_order_is_refused(number):
    answers = run(*shipped_tea(1), give_back(number, "tea", 9))
    assert answers[-1] == UNKNOWN_ORDER


@pytest.mark.parametrize("changed, error", [
    ({"item": "?", "count": 0}, bad_name("item")),
    ({"count": 0, "place": "?"}, bad_count("count")),
    ({"place": "?"}, bad_name("place")),
])
def test_wrong_field_of_a_return_comes_before_the_order(changed, error):
    assert run({**give_back(9, "tea", 1), **changed}) == [error]


def test_return_into_a_full_place_is_refused_and_not_counted():
    answers = run(
        *shipped_tea(3),
        limit("shelf", 1),
        give_back(1, "tea", 4),
        give_back(1, "tea", 2),
        give_back(1, "tea", 1),
    )
    assert answers[4:] == [too_many(3), place_full(1), left(2)]


def test_undo_takes_back_a_return():
    answers = run(
        *shipped_tea(2),
        give_back(1, "tea", 2),
        UNDO,
        stock("tea"),
        give_back(1, "tea", 2),
    )
    assert answers[4:] == [undone("return"), stock_answer(0), left(0)]


def test_return_ends_the_warning_and_its_undo_warns_again():
    answers = run(
        *shipped_tea(1),
        minimum("tea", 1),
        give_back(1, "tea", 1),
        UNDO,
    )
    assert answers[-2:] == [left(0), low(undone("return"), "tea")]


REDO = {"do": "redo"}
NOTHING_TO_REDO = {"error": "nothing-to-redo"}


def redone(command):
    return {"ok": {"redone": command}}


def test_redo_brings_back_every_kind_of_change_exactly():
    looks = [stock("tea"), stock("jam"), place("shelf"), place("cellar"),
             ITEMS, show_order(1), show_order(2)]
    changes = [
        receive("tea", "shelf", 9),
        delivery("cellar", ("jam", 2), ("tea", 1)),
        take("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 2),
        price("tea", 250),
        minimum("jam", 5),
        limit("shelf", 20),
        order("ann", ("tea", 4)),
        order("bob", ("jam", 1)),
        ship(1),
        cancel(2),
        give_back(1, "tea", 2),
    ]
    lines = []
    for change in changes:
        lines += [change, *looks]
    lines += [UNDO, *looks] * len(changes)
    lines += [REDO, *looks] * len(changes)
    answers = run(*lines, REDO, *[UNDO] * len(changes))

    size = len(looks) + 1
    blocks = [answers[start:start + size]
              for start in range(0, 3 * len(changes) * size, size)]
    made = blocks[:len(changes)]
    again = blocks[2 * len(changes):]
    for change, before, after in zip(changes, made, again):
        assert after[0]["ok"] == redone(change["do"])["ok"]
        assert after[1:] == before[1:]
    end = 3 * len(changes) * size
    assert answers[end] == NOTHING_TO_REDO
    names = [answer_line["ok"]["undone"] for answer_line in answers[end + 1:]]
    assert names == [change["do"] for change in reversed(changes)]


def test_redo_without_an_undo_is_refused():
    answers = run(REDO, receive("tea", "shelf", 1), REDO)
    assert [answers[0], answers[2]] == [NOTHING_TO_REDO] * 2


def test_a_new_change_ends_what_can_be_brought_back():
    answers = run(
        receive("tea", "shelf", 1), receive("tea", "shelf", 2), UNDO, UNDO,
        REDO, receive("tea", "shelf", 4), REDO, stock("tea"),
    )
    assert answers[-2:] == [NOTHING_TO_REDO, stock_answer(5, ("shelf", 5))]


@pytest.mark.parametrize("no_change", [
    stock("tea"), place("shelf"), ITEMS, {"do": "sell"}, "not json",
    take("tea", "shelf", 9), receive("?", "shelf", 1), show_order(1),
])
def test_questions_and_errors_keep_what_can_be_brought_back(no_change):
    answers = run(receive("tea", "shelf", 2), UNDO, no_change, REDO)
    assert answers[-1] == redone("receive")


def test_redo_is_not_stopped_by_a_limit_and_warns():
    shop = Shop()

    def ask(request_line):
        return answer(shop, json.dumps(request_line))

    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 3))
    ask(take("tea", "shelf", 5))
    ask(UNDO)
    assert ask(REDO) == low(redone("take"), "tea")
    ask(UNDO)
    ask(UNDO)
    ask(UNDO)
    # Set without a change of its own, which would end what can be redone.
    shop.stock.set_limit("shelf", 1)
    assert ask(REDO) == redone("receive")
    assert shop.stock.total("tea") == 5


def recipe(kit, *parts):
    return {"do": "recipe", "kit": kit,
            "parts": [{"item": item, "count": count} for item, count in parts]}


def recipe_set(kit, parts):
    return {"ok": {"kit": kit, "parts": parts}}


def build(kit, place_name, count):
    return {"do": "build", "kit": kit, "place": place_name, "count": count}


def built(count):
    return {"ok": {"count": count}}


def short(item, have):
    return {"error": "not-enough", "item": item, "have": have}


def test_build_turns_parts_at_the_place_into_kits():
    answers = run(
        recipe("box", ("tea", 2), ("jam", 1)),
        receive("tea", "shelf", 7),
        receive("jam", "shelf", 3),
        build("box", "shelf", 2),
        build("Box ", "shelf", 1),
        {"do": "place", "place": "shelf"},
    )
    assert answers[0] == recipe_set("box", 2)
    assert answers[3:] == [
        built(2), built(3), listed("count", ("box", 3), ("tea", 1))]


def test_entries_of_one_item_are_joined_where_the_first_stands():
    answers = run(
        recipe("box", ("tea", 1), ("jam", 1), ("TEA", 2)),
        build("box", "shelf", 1),
        receive("tea", "shelf", 2),
        build("box", "shelf", 1),
    )
    assert answers[0] == recipe_set("box", 2)
    assert answers[1] == short("tea", 0)
    assert answers[3] == short("tea", 2)


def test_short_part_is_reported_and_nothing_changes():
    answers = run(
        recipe("box", ("tea", 2), ("jam", 2)),
        receive("tea", "shelf", 4),
        receive("jam", "shelf", 3),
        receive("jam", "cellar", 9),
        build("box", "shelf", 2),
        stock("tea"),
        UNDO,
    )
    assert answers[4:] == [
        short("jam", 3), stock_answer(4, ("shelf", 4)), undone("receive")]


def test_new_recipe_replaces_the_old_one_and_undo_restores_it():
    answers = run(
        recipe("box", ("tea", 1)),
        recipe("box", ("jam", 1)),
        build("box", "shelf", 1),
        UNDO,
        build("box", "shelf", 1),
        UNDO,
        build("box", "shelf", 1),
        {"do": "redo"},
        build("box", "shelf", 1),
    )
    assert answers[2:] == [
        short("jam", 0), undone("recipe"), short("tea", 0), undone("recipe"),
        {"error": "no-recipe"}, redone("recipe"), short("tea", 0)]


def test_kit_as_its_own_part_is_refused_and_keeps_the_old_recipe():
    answers = run(
        recipe("box", ("tea", 1)),
        recipe("box", ("jam", 1), ("Box", 1)),
        build("box", "shelf", 1),
    )
    assert answers[1:] == [{"error": "own-part"}, short("tea", 0)]


def test_build_into_a_full_place_counts_the_room_the_parts_free():
    answers = run(
        recipe("pair", ("tea", 1)),
        recipe("many", ("jam", 1)),
        receive("tea", "shelf", 2),
        receive("jam", "shelf", 1),
        limit("shelf", 3),
        build("pair", "shelf", 2),
        limit("shelf", 1),
        build("many", "shelf", 1),
        stock("jam"),
    )
    assert answers[5] == built(2)
    assert answers[7:] == [place_full(0), stock_answer(1, ("shelf", 1))]


def test_build_warns_of_low_parts_and_is_one_change_for_undo():
    answers = run(
        recipe("box", ("tea", 1), ("jam", 1)),
        receive("tea", "shelf", 1),
        receive("jam", "shelf", 1),
        minimum("tea", 1),
        build("box", "shelf", 1),
        UNDO,
        stock("box"),
        stock("tea"),
    )
    assert answers[4:] == [
        low(built(1), "tea"), undone("build"), stock_answer(0),
        stock_answer(1, ("shelf", 1))]


@pytest.mark.parametrize("request_line, error", [
    (recipe("?", ("tea", 1)), bad_name("kit")),
    (recipe("box"), {"error": "bad-list", "field": "parts"}),
    (recipe("box", ("tea", 0)), {**bad_count("count"), "line": 1}),
    (build("?", "shelf", 1), bad_name("kit")),
    (build("box", "?", 1), bad_name("place")),
    (build("box", "shelf", 0), bad_count("count")),
])
def test_wrong_field_of_a_kit_command_is_refused(request_line, error):
    assert run(request_line) == [error]


def test_order_warns_and_shipping_it_does_not_warn_again():
    answers = run(
        receive("tea", "shelf", 10),
        minimum("tea", 5),
        order("ann", ("tea", 6)),
        ship(1),
    )
    assert answers[2] == low(ordered(1), "tea")
    assert "low" not in answers[3]


def test_pieces_of_all_open_orders_count_together():
    answers = run(
        receive("tea", "shelf", 10),
        minimum("tea", 5),
        order("ann", ("tea", 3), ("tea", 2)),
        order("bob", ("tea", 1)),
    )
    assert answers[-2:] == [ordered(1), low(ordered(2), "tea")]


def test_cancelled_order_no_longer_counts():
    answers = run(
        minimum("tea", 5),
        receive("tea", "shelf", 10),
        order("ann", ("tea", 6)),
        cancel(1),
        order("bob", ("tea", 6)),
    )
    assert answers[-1] == low(ordered(2), "tea")


def test_shipped_order_no_longer_counts():
    answers = run(
        receive("tea", "shelf", 10),
        minimum("tea", 2),
        order("ann", ("tea", 6)),
        ship(1),
        order("bob", ("tea", 2)),
        order("cy", ("tea", 1)),
    )
    assert answers[-2:] == [ordered(2), low(ordered(3), "tea")]


def test_minimum_warns_if_open_orders_leave_too_few():
    answers = run(
        receive("tea", "shelf", 3),
        order("ann", ("tea", 3)),
        minimum("tea", 1),
    )
    assert answers[-1] == low(minimum_set("tea", 1), "tea")


@pytest.mark.parametrize("minimums", [[], [minimum("tea", 1), minimum("tea", 0)]])
def test_item_without_minimum_is_never_low_however_much_is_ordered(minimums):
    answers = run(*minimums, order("ann", ("tea", 6)))
    assert answers[-1] == ordered(1)


def test_undo_and_redo_of_an_order_and_a_cancel_warn():
    answers = run(
        receive("tea", "shelf", 5),
        minimum("tea", 1),
        order("ann", ("tea", 5)),
        UNDO,
        REDO,
        cancel(1),
        UNDO,
    )
    assert answers[2] == low(ordered(1), "tea")
    assert answers[3] == undone("order")
    assert answers[4] == low(redone("order"), "tea")
    assert answers[-1] == low(undone("cancel"), "tea")


def close_place(place_name, target):
    return {"do": "close-place", "place": place_name, "to": target}


def moved(*items):
    return {"ok": {"moved": [
        {"item": item, "count": count} for item, count in items]}}


SAME_PLACE = {"error": "same-place"}


def test_close_place_moves_everything_and_lists_it_by_item():
    answers = run(
        receive("tea", "cellar", 5),
        receive("jam", "cellar", 2),
        receive("tea", "shelf", 1),
        receive("oil", "attic", 4),
        close_place(" Cellar", "SHELF"),
        {"do": "place", "place": "cellar"},
        {"do": "place", "place": "shelf"},
        stock("oil"),
    )
    assert answers[4:] == [
        moved(("jam", 2), ("tea", 5)),
        listed("count"),
        listed("count", ("jam", 2), ("tea", 6)),
        stock_answer(4, ("attic", 4))]


def test_close_place_that_does_not_fit_changes_nothing():
    answers = run(
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 5),
        receive("oil", "shelf", 1),
        limit("shelf", 7),
        limit("cellar", 7),
        close_place("cellar", "shelf"),
        {"do": "place", "place": "cellar"},
        receive("tea", "cellar", 1),
    )
    assert answers[5:] == [
        place_full(6),
        listed("count", ("jam", 2), ("tea", 5)),
        place_full(0)]


def test_close_place_may_fill_the_target_exactly():
    answers = run(
        receive("jam", "cellar", 2),
        receive("tea", "cellar", 5),
        limit("shelf", 7),
        close_place("cellar", "shelf"),
    )
    assert answers[-1] == moved(("jam", 2), ("tea", 5))


def test_closing_an_empty_place_succeeds_even_if_target_is_overfull():
    answers = run(
        receive("tea", "shelf", 5),
        limit("shelf", 1),
        close_place("cellar", "shelf"),
    )
    assert answers[-1] == moved()


@pytest.mark.parametrize("before", [[], [receive("tea", "shelf", 1)]])
def test_closing_a_place_into_itself_is_refused(before):
    answers = run(*before, close_place("shelf", " Shelf"))
    assert answers[-1] == SAME_PLACE


@pytest.mark.parametrize("request_line, error", [
    (close_place("?", "?"), bad_name("place")),
    (close_place("shelf", "?"), bad_name("to")),
    ({"do": "close-place", "place": "shelf"}, bad_name("to")),
])
def test_wrong_field_of_close_place_is_refused(request_line, error):
    assert run(request_line) == [error]


@pytest.mark.parametrize("stored", [[], [receive("tea", "cellar", 1)]])
def test_closed_place_has_no_limit_when_used_again(stored):
    answers = run(
        limit("cellar", 1),
        *stored,
        close_place("cellar", "shelf"),
        receive("tea", "cellar", 9),
    )
    assert answers[-1] == {"ok": {"count": 9}}


def test_undo_and_redo_of_close_place_restore_pieces_and_limit():
    answers = run(
        receive("tea", "cellar", 2),
        limit("cellar", 2),
        close_place("cellar", "shelf"),
        UNDO,
        stock("tea"),
        receive("tea", "cellar", 1),
    )
    assert answers[3:] == [
        undone("close-place"),
        stock_answer(2, ("cellar", 2)),
        place_full(0)]


def test_redo_of_close_place_removes_the_limit_again():
    answers = run(
        receive("tea", "cellar", 2),
        limit("cellar", 2),
        close_place("cellar", "shelf"),
        UNDO,
        {"do": "redo"},
        stock("tea"),
        receive("tea", "cellar", 9),
    )
    assert answers[-3:] == [
        redone("close-place"),
        stock_answer(2, ("shelf", 2)),
        {"ok": {"count": 9}}]


def discount(item, lowest, percent):
    return {"do": "discount", "item": item, "from": lowest, "percent": percent}


def amounts(shown):
    """Return the amounts of the lines and the amount of the order."""
    return [line["amount"] for line in shown["ok"]["lines"]], (
        shown["ok"]["amount"])


def test_discount_answers_item_from_and_percent_in_stored_form():
    assert run(discount(" Tea ", 10, 15)) == [
        {"ok": {"item": "tea", "from": 10, "percent": 15}}]


@pytest.mark.parametrize("count, amount", [(9, 297), (10, 281), (11, 309)])
def test_discount_applies_from_its_count_on_and_rounds(count, amount):
    answers = run(
        price("tea", 33), discount("tea", 10, 15),
        order("ann", ("tea", count)), show_order(1))
    assert amounts(answers[-1]) == ([amount], amount)
    assert answers[-1]["ok"]["lines"][0]["price"] == 33


def test_discount_counts_joined_entries_and_order_sums_rounded_lines():
    answers = run(
        price("tea", 1), price("jam", 1),
        discount("tea", 2, 25), discount("jam", 2, 25),
        order("ann", ("tea", 1), ("jam", 2), ("tea", 1)), show_order(1))
    # Each line is 1.5 cents and becomes 2.
    assert amounts(answers[-1]) == ([2, 2], 4)


@pytest.mark.parametrize("percent, amount", [(0, 1000), (50, 500), (100, 0)])
def test_new_discount_replaces_the_old_one(percent, amount):
    answers = run(
        price("tea", 100), discount("tea", 1, 15),
        discount("tea", 10, percent), order("ann", ("tea", 10)), show_order(1))
    assert amounts(answers[-1]) == ([amount], amount)


def test_order_keeps_the_discounts_that_held_when_it_was_made():
    answers = run(
        price("tea", 100), order("ann", ("tea", 2)),
        discount("tea", 1, 10), order("ann", ("tea", 2)),
        discount("tea", 1, 0), show_order(1), show_order(2))
    assert [amounts(shown)[1] for shown in answers[-2:]] == [200, 180]


def test_undo_of_a_discount_restores_the_one_before():
    answers = run(
        price("tea", 100), discount("tea", 1, 10), discount("tea", 1, 20),
        {"do": "undo"}, order("ann", ("tea", 1)), show_order(1))
    assert answers[3] == {"ok": {"undone": "discount"}}
    assert amounts(answers[-1])[1] == 90


def test_undone_discount_can_be_made_again():
    answers = run(
        price("tea", 100), discount("tea", 1, 10), {"do": "undo"},
        {"do": "redo"}, order("ann", ("tea", 1)), show_order(1))
    assert answers[3] == {"ok": {"redone": "discount"}}
    assert amounts(answers[-1])[1] == 90


@pytest.mark.parametrize("changed, error", [
    ({"item": "?"}, {"error": "bad-name", "field": "item"}),
    ({"from": 0}, {"error": "bad-count", "field": "from"}),
    ({"from": 1_000_001}, {"error": "bad-count", "field": "from"}),
    ({"percent": -1}, {"error": "bad-count", "field": "percent"}),
    ({"percent": 101}, {"error": "bad-count", "field": "percent"}),
    ({"percent": 1.5}, {"error": "bad-count", "field": "percent"}),
    ({"percent": True}, {"error": "bad-count", "field": "percent"}),
    ({"from": None, "percent": None},
     {"error": "bad-count", "field": "from"}),
])
def test_wrong_field_of_a_discount_is_refused(changed, error):
    assert run({**discount("tea", 1, 10), **changed}) == [error]


NEEDED = {"do": "needed"}


def needed_entry(item, buy, *orders):
    return {"item": item, "buy": buy, "orders": list(orders)}


def test_needed_is_empty_when_nothing_is_needed():
    answers = run(
        NEEDED, receive("tea", "shelf", 3), minimum("tea", 1),
        order("ann", ("tea", 2)), NEEDED)
    assert [answers[0], answers[-1]] == [{"ok": []}] * 2


def test_needed_adds_open_orders_and_minimum_and_subtracts_all_places():
    answers = run(
        receive("tea", "shelf", 2), receive("tea", "cellar", 1),
        order("ann", ("tea", 3)), minimum("jam", 3),
        order("bob", ("tea", 2)), minimum("tea", 2), NEEDED)
    assert answers[-1] == {"ok": [
        needed_entry("jam", 3), needed_entry("tea", 4, 1, 2)]}


def test_needed_lists_ordered_item_without_minimum_sorted_by_name():
    answers = run(
        order("ann", ("tea", 1), ("ab", 2), ("a-b", 1), ("a1", 1)), NEEDED)
    assert answers[-1] == {"ok": [
        needed_entry("a-b", 1, 1), needed_entry("a1", 1, 1),
        needed_entry("ab", 2, 1), needed_entry("tea", 1, 1)]}


def test_needed_leaves_out_shipped_and_cancelled_orders():
    answers = run(
        receive("tea", "shelf", 1), minimum("tea", 1),
        order("ann", ("tea", 1)), order("bob", ("tea", 5)),
        order("cat", ("tea", 2)), {"do": "ship", "order": 1},
        {"do": "cancel", "order": 2}, NEEDED)
    assert answers[-1] == {"ok": [needed_entry("tea", 3, 3)]}


def test_needed_does_not_list_the_parts_of_a_kit():
    answers = run(
        {"do": "recipe", "kit": "box",
         "parts": [{"item": "tea", "count": 2}]},
        order("ann", ("box", 1)), NEEDED)
    assert answers[-1] == {"ok": [needed_entry("box", 1, 1)]}


def test_needed_is_no_change_to_undo():
    answers = run(minimum("tea", 1), NEEDED, {"do": "undo"}, NEEDED)
    assert answers[-2:] == [{"ok": {"undone": "minimum"}}, {"ok": []}]
