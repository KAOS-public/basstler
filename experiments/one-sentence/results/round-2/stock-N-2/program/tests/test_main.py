"""Tests that talk to the program as a user does: JSON lines in and out."""

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*requests):
    """Start the program, send the requests and return its answers."""
    lines = "".join(json.dumps(request) + "\n" for request in requests)
    done = subprocess.run(
        [sys.executable, str(MAIN)], input=lines,
        capture_output=True, text=True, check=True, timeout=10,
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def receive(item, place, count):
    return {"do": "receive", "item": item, "place": place, "count": count}


def ask_stock(item):
    return {"do": "stock", "item": item}


def stock_answer(*places):
    return {"ok": {
        "total": sum(count for _, count in places),
        "places": [{"place": place, "count": count} for place, count in places],
    }}


def test_receive_answers_the_count_at_that_place():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "cellar", 2),
        receive("tea", "shelf", 3),
    )
    assert answers == [{"ok": {"count": n}} for n in (5, 2, 8)]


def test_stock_lists_places_by_character_codes_with_total():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "attic", 1),
        receive("tea", "a1", 2),
        receive("tea", "a-z", 4),
        receive("coffee", "shelf", 9),
        ask_stock("tea"),
    )
    assert answers[-1] == stock_answer(
        ("a-z", 4), ("a1", 2), ("attic", 1), ("shelf", 5))


def test_stock_of_an_item_without_pieces_is_empty():
    assert run(ask_stock("tea")) == [stock_answer()]


def test_places_without_pieces_are_not_listed():
    answers = run(
        receive("tea", "shelf", 1), take("tea", "shelf", 1), ask_stock("tea"))
    assert answers[-1] == stock_answer()


def test_fields_not_described_are_ignored():
    assert run({**receive("tea", "shelf", 5), "extra": True}) == [
        {"ok": {"count": 5}}]


@pytest.mark.parametrize("request_", [
    {}, {"do": "sell"}, {"do": None}, {"do": 1}, {"do": ["stock"]}, {"do": {}},
])
def test_other_or_missing_do_is_refused_and_the_program_goes_on(request_):
    assert run(request_, ask_stock("tea")) == [
        {"error": "unknown-command"}, stock_answer()]


def test_each_request_is_answered_before_the_next_is_sent():
    with subprocess.Popen(
        [sys.executable, str(MAIN)], text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as program:
        # If an answer is held back, the kill ends the waiting readline.
        watchdog = threading.Timer(10, program.kill)
        watchdog.start()
        for count in (1, 2):
            program.stdin.write(json.dumps(receive("tea", "shelf", 1)) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == {"ok": {"count": count}}
        watchdog.cancel()
        program.stdin.close()


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def move(item, source, target, count):
    return {"do": "move", "item": item, "from": source, "to": target,
            "count": count}


def not_enough(have):
    return {"error": "not-enough", "have": have}


def test_take_answers_the_count_left_at_that_place():
    answers = run(
        receive("tea", "shelf", 5),
        take("tea", "shelf", 2),
        take("tea", "shelf", 3),
        ask_stock("tea"),
    )
    assert answers[1:] == [
        {"ok": {"count": 3}}, {"ok": {"count": 0}}, stock_answer()]


def test_move_answers_both_counts_and_changes_the_stock():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 1),
        move("tea", "shelf", "cellar", 2),
        ask_stock("tea"),
    )
    assert answers[1:] == [
        {"ok": {"from": 2, "to": 1}},
        {"ok": {"from": 0, "to": 3}},
        stock_answer(("cellar", 3)),
    ]


@pytest.mark.parametrize("request_", [
    take("tea", "shelf", 3), move("tea", "shelf", "cellar", 3),
])
def test_too_few_pieces_are_refused_and_nothing_changes(request_):
    answers = run(receive("tea", "shelf", 2), request_, ask_stock("tea"))
    assert answers[1:] == [not_enough(2), stock_answer(("shelf", 2))]


@pytest.mark.parametrize("request_", [
    take("tea", "attic", 1),
    take("coffee", "shelf", 1),
    move("tea", "attic", "shelf", 1),
    move("coffee", "shelf", "attic", 1),
])
def test_a_place_without_the_item_has_zero(request_):
    answers = run(receive("tea", "shelf", 2), request_)
    assert answers[-1] == not_enough(0)


@pytest.mark.parametrize("count", [1, 9])
def test_move_to_the_same_place_is_refused(count):
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "shelf", count),
        ask_stock("tea"),
    )
    assert answers[1:] == [{"error": "same-place"}, stock_answer(("shelf", 2))]


def bad_name(field):
    return {"error": "bad-name", "field": field}


def test_spellings_of_a_name_mean_the_same_and_are_shown_in_stored_form():
    answers = run(
        receive("Tea", " Shelf", 5),
        take(" tea", "SHELF ", 1),
        move("TEA", "shelf", "  Cellar  ", 1),
        ask_stock(" tEa "),
    )
    assert answers == [
        {"ok": {"count": 5}},
        {"ok": {"count": 4}},
        {"ok": {"from": 3, "to": 1}},
        stock_answer(("cellar", 1), ("shelf", 3)),
    ]


@pytest.mark.parametrize("name", ["a", "z9-", "a-1", "a" * 20, "  " + "B" * 20 + "  "])
def test_names_within_the_rule_are_accepted(name):
    assert run(receive(name, name, 1)) == [{"ok": {"count": 1}}]


@pytest.mark.parametrize("name", [
    "", "   ", "a" * 21, "1tea", "-tea", "green tea", "tea_1", "tea.",
    "\ttea", "tea\n", "\u00a0tea", "th\u00e9", "\u212aelvin", "tea\u0661",
    None, 1, True, ["tea"], {"name": "tea"},
])
def test_names_breaking_the_rule_are_refused(name):
    assert run(ask_stock(name)) == [bad_name("item")]


@pytest.mark.parametrize("request_, field", [
    (receive("tea", "shelf", 1), "item"),
    (receive("tea", "shelf", 1), "place"),
    (take("tea", "shelf", 1), "item"),
    (take("tea", "shelf", 1), "place"),
    (move("tea", "shelf", "cellar", 1), "item"),
    (move("tea", "shelf", "cellar", 1), "from"),
    (move("tea", "shelf", "cellar", 1), "to"),
    (ask_stock("tea"), "item"),
])
def test_a_wrong_or_missing_name_is_reported_with_its_field(request_, field):
    missing = {key: value for key, value in request_.items() if key != field}
    answers = run({**request_, field: "?"}, missing, ask_stock("tea"))
    assert answers == [bad_name(field), bad_name(field), stock_answer()]


@pytest.mark.parametrize("request_, field", [
    (receive("?", "?", 1), "item"),
    (take("?", "?", 1), "item"),
    (move("?", "?", "?", 1), "item"),
    (move("tea", "?", "?", 1), "from"),
])
def test_the_first_wrong_name_is_reported(request_, field):
    # The keys are sent in reverse: their order must not matter.
    assert run(dict(reversed(request_.items()))) == [bad_name(field)]


def test_a_bad_name_is_reported_before_the_stock_is_looked_at():
    assert run(move("tea", "shelf", "?", 9)) == [bad_name("to")]


def test_places_are_compared_in_their_stored_form():
    assert run(move("tea", "Shelf", " shelf", 1)) == [{"error": "same-place"}]


def bad_count(field="count"):
    return {"error": "bad-count", "field": field}


CALLS_WITH_A_COUNT = [
    receive("tea", "shelf", 1),
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
]


@pytest.mark.parametrize("request_", CALLS_WITH_A_COUNT)
@pytest.mark.parametrize("count", [
    0, -1, 1_000_001, 10**30, 5.0, 1.5, "5", "", True, False, None, [1], {},
    float("nan"), float("inf"),
])
def test_a_wrong_count_is_refused_and_nothing_changes(request_, count):
    answers = run(
        receive("tea", "shelf", 2), {**request_, "count": count},
        ask_stock("tea"))
    assert answers[1:] == [bad_count(), stock_answer(("shelf", 2))]


@pytest.mark.parametrize("request_", CALLS_WITH_A_COUNT)
def test_a_missing_count_is_refused(request_):
    missing = {key: value for key, value in request_.items() if key != "count"}
    assert run(missing) == [bad_count()]


@pytest.mark.parametrize("written", [
    "5.0", "1e3", "1E3", "-0", "9" * 5000, "-" + "9" * 5000,
])
def test_a_count_is_judged_as_it_is_written(written):
    line = json.dumps(receive("tea", "shelf", "N")).replace('"N"', written)
    done = subprocess.run(
        [sys.executable, str(MAIN)], input=line + "\n",
        capture_output=True, text=True, check=True, timeout=10,
    )
    assert json.loads(done.stdout) == bad_count()


def test_counts_at_the_bounds_are_accepted_and_may_add_up_beyond_them():
    answers = run(
        receive("tea", "shelf", 1),
        receive("tea", "shelf", 1_000_000),
        take("tea", "shelf", 1_000_000),
    )
    assert answers == [{"ok": {"count": n}} for n in (1, 1_000_001, 1)]


@pytest.mark.parametrize("request_, expected", [
    (receive("?", "shelf", 0), bad_name("item")),
    (take("tea", "?", 0), bad_name("place")),
    (move("tea", "shelf", "?", 0), bad_name("to")),
    (move("tea", "shelf", "shelf", 0), bad_count()),
    (move("tea", "shelf", "cellar", 0), bad_count()),
    (take("tea", "shelf", 1_000_001), bad_count()),
])
def test_all_fields_are_checked_in_order_before_anything_else(request_, expected):
    assert run(dict(reversed(request_.items()))) == [expected]


def ask_place(place):
    return {"do": "place", "place": place}


ASK_ITEMS = {"do": "items"}


def test_place_lists_its_items_by_character_codes():
    answers = run(
        receive("tea", "shelf", 2),
        receive("a1", "shelf", 1),
        receive("Coffee", "Shelf", 4),
        receive("a-z", "shelf", 3),
        receive("cocoa", "cellar", 7),
        ask_place(" SHELF "),
    )
    assert answers[-1] == {"ok": [
        {"item": "a-z", "count": 3},
        {"item": "a1", "count": 1},
        {"item": "coffee", "count": 4},
        {"item": "tea", "count": 2},
    ]}


def test_items_lists_totals_over_all_places_by_character_codes():
    answers = run(
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 1),
        receive("a1", "shelf", 1_000_000),
        receive("a1", "attic", 1_000_000),
        receive("a-z", "attic", 3),
        ASK_ITEMS,
    )
    assert answers[-1] == {"ok": [
        {"item": "a-z", "total": 3},
        {"item": "a1", "total": 2_000_000},
        {"item": "tea", "total": 3},
    ]}


def test_lists_are_empty_without_pieces():
    answers = run(
        ASK_ITEMS, ask_place("shelf"),
        receive("tea", "shelf", 1), take("tea", "shelf", 1),
        ASK_ITEMS, ask_place("shelf"), ask_place("never"),
    )
    empty = {"ok": []}
    assert answers[:2] == [empty, empty]
    assert answers[4:] == [empty, empty, empty]


def test_lists_follow_moved_pieces():
    answers = run(
        receive("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 1),
        ask_place("shelf"), ask_place("cellar"), ASK_ITEMS,
    )
    assert answers[2:] == [
        {"ok": []},
        {"ok": [{"item": "tea", "count": 1}]},
        {"ok": [{"item": "tea", "total": 1}]},
    ]


@pytest.mark.parametrize("request_", [
    ask_place("?"), ask_place(None), {"do": "place"},
])
def test_place_refuses_a_wrong_or_missing_name(request_):
    assert run(request_) == [bad_name("place")]


UNDO = {"do": "undo"}
NOTHING_TO_UNDO = {"error": "nothing-to-undo"}


def undone(command):
    return {"ok": {"undone": command}}


def test_undo_takes_back_changes_one_by_one_back_to_the_start():
    look = (ask_stock("tea"), ask_place("shelf"), ask_place("cellar"), ASK_ITEMS)
    changes = (
        receive("tea", "shelf", 5),
        take("tea", "shelf", 2),
        move("tea", "shelf", "cellar", 3),
        receive("coffee", "cellar", 1),
    )
    requests = list(look)
    for change in changes:
        requests += [change, *look]
    for _ in changes:
        requests += [UNDO, *look]
    answers = run(*requests, UNDO)

    step = len(look) + 1
    # What was seen at the start and after each change.
    seen = [answers[:len(look)]] + [
        answers[len(look) + i * step + 1:][:len(look)]
        for i in range(len(changes))]
    back = answers[len(look) + len(changes) * step:-1]
    for i, command in enumerate(["receive", "move", "take", "receive"]):
        assert back[i * step] == undone(command)
        assert back[i * step + 1:][:len(look)] == seen[-2 - i]
    assert answers[-1] == NOTHING_TO_UNDO


def test_undo_with_nothing_done_is_refused():
    assert run(UNDO, UNDO) == [NOTHING_TO_UNDO, NOTHING_TO_UNDO]


def test_undo_passes_over_questions_and_refused_calls():
    answers = run(
        receive("tea", "shelf", 2),
        ask_stock("tea"), ask_place("shelf"), ASK_ITEMS,
        take("tea", "shelf", 3),
        move("tea", "shelf", "shelf", 1),
        receive("?", "shelf", 1),
        {"do": "sell"},
        UNDO, ask_stock("tea"), UNDO,
    )
    assert answers[-3:] == [undone("receive"), stock_answer(), NOTHING_TO_UNDO]


def test_changes_after_an_undo_can_be_undone():
    answers = run(
        receive("tea", "shelf", 2),
        receive("tea", "shelf", 3),
        UNDO,
        take("tea", "shelf", 1),
        UNDO, ask_stock("tea"),
        UNDO, ask_stock("tea"),
        UNDO,
    )
    assert answers[4:] == [
        undone("take"), stock_answer(("shelf", 2)),
        undone("receive"), stock_answer(), NOTHING_TO_UNDO,
    ]


def delivery(place, *lines):
    return {"do": "delivery", "place": place,
            "lines": [{"item": item, "count": count} for item, count in lines]}


def test_delivery_receives_all_lines_and_answers_the_pieces():
    answers = run(
        receive("tea", "shelf", 1),
        delivery(" Shelf", ("tea", 5), ("Jam", 2), ("TEA ", 3)),
        ask_place("shelf"),
    )
    assert answers[1:] == [
        {"ok": {"pieces": 10}},
        {"ok": [{"item": "jam", "count": 2}, {"item": "tea", "count": 9}]},
    ]


def test_a_delivery_is_one_change():
    answers = run(
        delivery("shelf", ("tea", 5), ("jam", 2), ("tea", 1)),
        UNDO, ASK_ITEMS, UNDO,
    )
    assert answers[1:] == [undone("delivery"), {"ok": []}, NOTHING_TO_UNDO]


@pytest.mark.parametrize("lines", [[], None, "tea", 1, True, {}, {"item": "tea"}])
def test_a_wrong_list_is_refused(lines):
    request_ = {**delivery("shelf"), "lines": lines}
    assert run(request_) == [{"error": "bad-list", "field": "lines"}]


def test_a_missing_list_is_refused():
    assert run({"do": "delivery", "place": "shelf"}) == [
        {"error": "bad-list", "field": "lines"}]


GOOD_ENTRY = {"item": "tea", "count": 1}


@pytest.mark.parametrize("entry, error", [
    ({"item": "?", "count": 0}, bad_name("item")),
    ({"item": "tea", "count": 0}, bad_count()),
    ({"item": "tea"}, bad_count()),
    ({}, bad_name("item")),
    (None, bad_name("item")),
    ("tea", bad_name("item")),
    ([], bad_name("item")),
])
def test_a_wrong_entry_is_reported_with_its_line_and_nothing_changes(entry, error):
    request_ = {**delivery("shelf"), "lines": [GOOD_ENTRY, entry, {}]}
    answers = run(request_, ASK_ITEMS, UNDO)
    assert answers == [{**error, "line": 2}, {"ok": []}, NOTHING_TO_UNDO]


@pytest.mark.parametrize("request_, expected", [
    (delivery("?"), bad_name("place")),
    (delivery("?", ("?", 0)), bad_name("place")),
    (delivery("shelf", ("tea", 0), ("?", 1)), {**bad_count(), "line": 1}),
])
def test_the_list_is_checked_when_its_turn_comes(request_, expected):
    assert run(dict(reversed(request_.items()))) == [expected]
