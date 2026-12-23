import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"
UNKNOWN = {"error": "unknown-command"}


def run(*requests, env=None):
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in requests)
    return run_text(text, env)


def run_text(text, env=None):
    done = subprocess.run(
        [sys.executable, str(MAIN)],
        input=text.encode("utf-8"),
        capture_output=True,
        check=True,
        timeout=10,
        env={**os.environ, **(env or {})},
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def receive(item, place, count):
    return {"do": "receive", "item": item, "place": place, "count": count}


def stock(item):
    return {"do": "stock", "item": item}


def test_receive_then_stock():
    assert run(receive("tea", "shelf", 5), stock("tea")) == [
        {"ok": {"count": 5}},
        {"ok": {"total": 5, "places": [{"place": "shelf", "count": 5}]}},
    ]


def test_receive_adds_up_per_item_and_place():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "cellar", 2),
        receive("coffee", "shelf", 9),
        receive("tea", "shelf", 3),
    )
    assert [a["ok"]["count"] for a in answers] == [5, 2, 9, 8]


def test_places_are_sorted_by_character_codes():
    names = ["b", "a", "a-1", "a10", "a2"]
    answers = run(*(receive("tea", n, 1) for n in names), stock("tea"))
    result = answers[-1]["ok"]
    assert [p["place"] for p in result["places"]] == ["a", "a-1", "a10", "a2", "b"]
    assert result["total"] == 5


def test_item_without_pieces():
    assert run(stock("tea")) == [{"ok": {"total": 0, "places": []}}]


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def move(item, source, target, count):
    return {"do": "move", "item": item, "from": source, "to": target, "count": count}


def short_of(have):
    return {"error": "not-enough", "have": have}


def places(**counts):
    listed = [{"place": p, "count": c} for p, c in sorted(counts.items())]
    return {"ok": {"total": sum(counts.values()), "places": listed}}


def test_take_removes_pieces():
    answers = run(receive("tea", "shelf", 5), take("tea", "shelf", 2), stock("tea"))
    assert answers[1:] == [{"ok": {"count": 3}}, places(shelf=3)]


def test_taking_everything_unlists_the_place():
    answers = run(receive("tea", "shelf", 2), take("tea", "shelf", 2), stock("tea"))
    assert answers[1:] == [{"ok": {"count": 0}}, places()]


def test_take_more_than_there_is_changes_nothing():
    answers = run(
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 9),
        take("tea", "shelf", 3),
        stock("tea"),
    )
    assert answers[2:] == [short_of(2), places(cellar=9, shelf=2)]


@pytest.mark.parametrize(
    "request_", [take("tea", "shelf", 1), move("tea", "shelf", "cellar", 1)]
)
def test_not_enough_where_the_item_never_was(request_):
    answers = run(receive("coffee", "shelf", 4), request_, stock("tea"))
    assert answers[1:] == [short_of(0), places()]


def test_move_brings_pieces_over():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 1),
        stock("tea"),
    )
    assert answers[1:] == [{"ok": {"from": 2, "to": 1}}, places(cellar=1, shelf=2)]


def test_move_everything_onto_existing_pieces():
    answers = run(
        receive("tea", "shelf", 3),
        receive("tea", "cellar", 4),
        move("tea", "shelf", "cellar", 3),
        stock("tea"),
    )
    assert answers[2:] == [{"ok": {"from": 0, "to": 7}}, places(cellar=7)]


def test_move_more_than_there_is_changes_nothing():
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "cellar", 3),
        stock("tea"),
    )
    assert answers[1:] == [short_of(2), places(shelf=2)]


@pytest.mark.parametrize("count", [1, 5])
def test_move_to_the_same_place(count):
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "shelf", count),
        stock("tea"),
    )
    assert answers[1:] == [{"error": "same-place"}, places(shelf=2)]


@pytest.mark.parametrize(
    "request_",
    [{}, {"do": "sell"}, {"do": None}, {"do": 1}, {"do": []}, {"do": {}}],
)
def test_unknown_command(request_):
    assert run(request_, stock("tea"))[0] == UNKNOWN


def test_extra_fields_are_ignored():
    assert run({**receive("tea", "shelf", 1), "note": "x"}) == [{"ok": {"count": 1}}]


def test_input_is_utf8_in_any_locale():
    env = {"PYTHONIOENCODING": "latin-1", "PYTHONUTF8": "0"}
    request = {**receive("tea", "shelf", 1), "note": "thé"}
    answers = run(request, receive("thé", "shelf", 1), env=env)
    assert answers == [{"ok": {"count": 1}}, bad_name("item")]


def test_each_answer_comes_before_the_next_request():
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUNBUFFERED"}
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=env,
    ) as process:
        watchdog = threading.Timer(10, process.kill)
        watchdog.start()
        for expected in (1, 2):
            process.stdin.write(json.dumps(receive("tea", "shelf", 1)) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == {"ok": {"count": expected}}
        process.stdin.close()
        watchdog.cancel()


def bad_name(field):
    return {"error": "bad-name", "field": field}


@pytest.mark.parametrize("typed", ["Tea", " tea", "TEA", "  tEa  "])
def test_spellings_of_a_name_mean_the_same(typed):
    answers = run(
        receive(typed, typed, 5),
        take("tea", "tea", 1),
        take(typed, typed, 1),
        move(typed, typed, "Cellar ", 1),
        stock(typed),
    )
    assert answers == [
        {"ok": {"count": 5}},
        {"ok": {"count": 4}},
        {"ok": {"count": 3}},
        {"ok": {"from": 2, "to": 1}},
        places(cellar=1, tea=2),
    ]


def test_same_place_is_told_by_the_names():
    answers = run(move("tea", "Shelf", " shelf ", 1))
    assert answers == [{"error": "same-place"}]


@pytest.mark.parametrize("name", ["a", "z9", "a-", "a--0", "a" * 20, "  " + "A" * 20])
def test_good_names(name):
    assert run(receive(name, name, 1)) == [{"ok": {"count": 1}}]


BAD_NAMES = [
    "",
    "   ",
    "a" * 21,
    "1tea",
    "-tea",
    "green tea",
    "green_tea",
    "tea.",
    "\ttea",
    "tea\n",
    "\u00a0tea",
    "thé",
    "\u212a",  # Kelvin sign, which lower() turns into k
    "\u0130",  # capital I with a dot
    "\u017f",  # long s
    "a\u0661",  # Arabic digit one
    None,
    1,
    True,
    [],
    ["tea"],
    {},
]


@pytest.mark.parametrize("name", BAD_NAMES)
def test_bad_names(name):
    assert run(stock(name)) == [bad_name("item")]


NAME_FIELDS = [
    (receive("tea", "shelf", 1), "item"),
    (receive("tea", "shelf", 1), "place"),
    (take("tea", "shelf", 1), "item"),
    (take("tea", "shelf", 1), "place"),
    (move("tea", "shelf", "cellar", 1), "item"),
    (move("tea", "shelf", "cellar", 1), "from"),
    (move("tea", "shelf", "cellar", 1), "to"),
    (stock("tea"), "item"),
]


@pytest.mark.parametrize("request_, field", NAME_FIELDS)
def test_every_name_field_is_checked(request_, field):
    missing = {key: value for key, value in request_.items() if key != field}
    answers = run({**request_, field: "?"}, missing, stock("tea"))
    assert answers == [bad_name(field), bad_name(field), places()]


@pytest.mark.parametrize(
    "request_, field",
    [
        (receive("?", "?", 1), "item"),
        (take("?", "?", 1), "item"),
        (move("?", "?", "?", 1), "item"),
        (move("tea", "?", "?", 1), "from"),
    ],
)
def test_first_bad_name_is_reported(request_, field):
    reordered = dict(reversed(list(request_.items())))
    assert run(request_, reordered) == [bad_name(field), bad_name(field)]


def test_command_is_not_a_name():
    requests = [{**stock("tea"), "do": do} for do in ("Stock", " stock")]
    assert run(*requests) == [UNKNOWN, UNKNOWN]


def bad_count(field="count"):
    return {"error": "bad-count", "field": field}


COUNT_REQUESTS = [
    receive("tea", "shelf", 1),
    take("tea", "shelf", 1),
    move("tea", "shelf", "cellar", 1),
]

BAD_COUNTS = [0, -1, 1_000_001, 10**30, 5.0, 1.5, float("inf"), float("nan")]
BAD_COUNTS += ["5", "", True, False, None, [], [1], {}]


@pytest.mark.parametrize("request_", COUNT_REQUESTS)
@pytest.mark.parametrize("count", BAD_COUNTS)
def test_bad_counts_change_nothing(request_, count):
    answers = run(
        receive("tea", "shelf", 2), {**request_, "count": count}, stock("tea")
    )
    assert answers[1:] == [bad_count(), places(shelf=2)]


@pytest.mark.parametrize("request_", COUNT_REQUESTS)
def test_missing_count(request_):
    missing = {key: value for key, value in request_.items() if key != "count"}
    assert run(missing) == [bad_count()]


@pytest.mark.parametrize(
    "number", ["1e3", "1E0", "5.0", "-0", "1" * 5000, "-" + "1" * 5000]
)
def test_numbers_as_written(number):
    line = '{"do": "receive", "item": "tea", "place": "shelf", "count": %s}\n'
    assert run_text(line % number) == [bad_count()]


def test_bounds_of_a_count():
    answers = run(
        receive("tea", "shelf", 1_000_000),
        receive("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 1_000_000),
        take("tea", "cellar", 1_000_000),
    )
    assert answers == [
        {"ok": {"count": 1_000_000}},
        {"ok": {"count": 1_000_001}},
        {"ok": {"from": 1, "to": 1_000_000}},
        {"ok": {"count": 0}},
    ]


@pytest.mark.parametrize(
    "request_, expected",
    [
        (receive("?", "shelf", 0), bad_name("item")),
        (receive("tea", "?", 0), bad_name("place")),
        (take("tea", "?", 0), bad_name("place")),
        (move("tea", "?", "cellar", 0), bad_name("from")),
        (move("tea", "shelf", "?", 0), bad_name("to")),
        (move("tea", "shelf", "shelf", 0), bad_count()),
        (take("tea", "shelf", 1_000_001), bad_count()),
    ],
)
def test_first_wrong_field_is_reported_before_other_checks(request_, expected):
    reordered = dict(reversed(list(request_.items())))
    assert run(request_, reordered) == [expected, expected]
