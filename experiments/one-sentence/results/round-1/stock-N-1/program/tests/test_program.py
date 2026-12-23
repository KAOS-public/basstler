"""Tests the program as its users see it: lines in, lines out."""

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run_lines(*lines):
    done = subprocess.run(
        [sys.executable, str(MAIN)],
        input="".join(line + "\n" for line in lines),
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=10,
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def run(*requests):
    return run_lines(*(json.dumps(r, ensure_ascii=False) for r in requests))


def receive(item, place, count):
    return {"do": "receive", "item": item, "place": place, "count": count}


def stock(item):
    return {"do": "stock", "item": item}


def take(item, place, count):
    return {"do": "take", "item": item, "place": place, "count": count}


def move(item, source, target, count):
    return {"do": "move", "item": item, "from": source, "to": target,
            "count": count}


def not_enough(have):
    return {"error": "not-enough", "have": have}


def stock_answer(*places):
    return {"ok": {
        "total": sum(count for _, count in places),
        "places": [{"place": place, "count": count} for place, count in places],
    }}


def test_receive_answers_count_now_at_place():
    answers = run(
        receive("tea", "shelf", 5),
        receive("tea", "shelf", 2),
        receive("tea", "cellar", 3),
    )
    assert answers == [{"ok": {"count": n}} for n in (5, 7, 3)]


def test_stock_lists_places_sorted_by_character_codes():
    names = ["shelf", "a2", "cellar", "a-z"]
    answers = run(*(receive("tea", name, 1) for name in names), stock("tea"))
    assert answers[-1] == stock_answer(
        ("a-z", 1), ("a2", 1), ("cellar", 1), ("shelf", 1))


def test_stock_counts_only_the_asked_item():
    answers = run(
        receive("tea", "shelf", 5), receive("salt", "shelf", 9), stock("tea"))
    assert answers[-1] == stock_answer(("shelf", 5))


def test_stock_of_item_without_pieces_is_empty():
    assert run(stock("tea")) == [stock_answer()]


def test_place_without_pieces_is_not_listed():
    answers = run(
        receive("tea", "shelf", 1), take("tea", "shelf", 1), stock("tea"))
    assert answers[-1] == stock_answer()


def test_undescribed_fields_are_ignored():
    assert run({**stock("tea"), "colour": "green"}) == [stock_answer()]


@pytest.mark.parametrize("line", [
    '{"do":"sell"}', '{"item":"tea"}', '{"do":null}', '{"do":["stock"]}',
    "{}", "[]", "5", "not json", "",
])
def test_unknown_command_and_program_goes_on(line):
    answers = run_lines(line, json.dumps(stock("tea")))
    assert answers == [{"error": "unknown-command"}, stock_answer()]


def test_each_answer_comes_before_the_next_request():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ) as process:
        watchdog = threading.Timer(10, process.kill)
        watchdog.start()
        for total in (1, 2):
            print(json.dumps(receive("tea", "shelf", 1)),
                  file=process.stdin, flush=True)
            reply = json.loads(process.stdout.readline())
            assert reply == {"ok": {"count": total}}
        watchdog.cancel()
        process.stdin.close()


def test_take_answers_count_left_at_place():
    answers = run(
        receive("tea", "shelf", 5),
        take("tea", "shelf", 2),
        take("tea", "shelf", 3),
        stock("tea"),
    )
    assert answers[1:] == [
        {"ok": {"count": 3}}, {"ok": {"count": 0}}, stock_answer()]


def test_move_answers_count_at_both_places():
    answers = run(
        receive("tea", "shelf", 3),
        move("tea", "shelf", "cellar", 1),
        move("tea", "shelf", "cellar", 2),
        stock("tea"),
    )
    assert answers[1:] == [
        {"ok": {"from": 2, "to": 1}},
        {"ok": {"from": 0, "to": 3}},
        stock_answer(("cellar", 3)),
    ]


@pytest.mark.parametrize("request_", [
    take("tea", "shelf", 3), move("tea", "shelf", "cellar", 3),
])
def test_not_enough_changes_nothing(request_):
    answers = run(receive("tea", "shelf", 2), request_, stock("tea"))
    assert answers[1:] == [not_enough(2), stock_answer(("shelf", 2))]


@pytest.mark.parametrize("request_", [
    take("tea", "attic", 1), move("tea", "attic", "shelf", 1),
])
def test_not_enough_at_place_without_the_item(request_):
    answers = run(receive("salt", "attic", 4), request_, stock("tea"))
    assert answers[1:] == [not_enough(0), stock_answer()]


@pytest.mark.parametrize("count", [1, 9])
def test_move_to_same_place_is_refused(count):
    answers = run(
        receive("tea", "shelf", 2),
        move("tea", "shelf", "shelf", count),
        stock("tea"),
    )
    assert answers[1:] == [
        {"error": "same-place"}, stock_answer(("shelf", 2))]
