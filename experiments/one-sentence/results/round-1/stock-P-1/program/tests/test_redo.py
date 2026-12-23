"""Bringing changes back: the command redo."""

import pytest
from test_listings import ITEMS, at_place, in_all, place
from test_main import UNKNOWN, move, places, receive, run, stock, take
from test_undo import UNDO, undone

REDO = {"do": "redo"}
NOTHING = {"error": "nothing-to-redo"}


def redone(command):
    return {"ok": {"redone": command}}


def call(do, **fields):
    return {"do": do, **fields}


def order(*lines):
    entries = [{"item": item, "count": count} for item, count in lines]
    return call("order", customer="ann", lines=entries)


def show(number):
    return call("show-order", order=number)


QUESTIONS = [stock("tea"), stock("jam"), ITEMS, place("shelf"), show(1), show(2)]

SETUP = [
    receive("tea", "shelf", 9),
    call("price", item="tea", price=5),
    order(("tea", 2)),
]


@pytest.mark.parametrize(
    "change",
    [
        receive("jam", "cellar", 3),
        take("tea", "shelf", 9),
        move("tea", "shelf", "cellar", 4),
        call("delivery", place="attic", lines=[{"item": "jam", "count": 2}] * 2),
        order(("tea", 1)),
        call("ship", order=1),
        call("cancel", order=1),
        call("minimum", item="tea", count=20),
        call("price", item="tea", price=7),
        call("limit", place="shelf", count=10),
    ],
)
def test_redo_restores_everything(change):
    probes = [
        *QUESTIONS,
        receive("tea", "shelf", 2),  # tells the limit and the minimum
        order(("tea", 1)),  # tells the number and the price
        show(2),
        show(3),
    ]
    plain = run(*SETUP, change, *probes)
    again = run(*SETUP, change, UNDO, REDO, *probes)
    start = len(SETUP) + 1
    assert again[start + 1]["ok"] == {"redone": change["do"]}
    assert again[start + 2 :] == plain[start:]


def test_redo_return():
    back = call("return", order=1, item="tea", count=2, place="shelf")
    answers = run(*SETUP, call("ship", order=1), back, UNDO, REDO, back)
    assert answers[-2:] == [redone("return"), {"error": "too-many", "left": 0}]


def test_nothing_to_redo():
    assert run(REDO) == [NOTHING]
    assert run(receive("tea", "shelf", 1), REDO)[1] == NOTHING
    assert run(receive("tea", "shelf", 1), UNDO, REDO, REDO)[3] == NOTHING


def test_several_in_reverse_order_and_back_again():
    changes = [
        receive("tea", "shelf", 5),
        move("tea", "shelf", "cellar", 5),
        take("tea", "cellar", 1),
    ]
    names = ["receive", "move", "take"]
    back = [UNDO] * 3
    forth = [REDO] * 3
    answers = run(*changes, *back, *forth, stock("tea"), REDO, *back, stock("tea"))
    assert answers[6:] == [
        *[redone(name) for name in names],
        places(cellar=4),
        NOTHING,
        *[undone(name) for name in reversed(names)],
        places(),
    ]


@pytest.mark.parametrize(
    "between",
    [
        stock("tea"),
        take("tea", "shelf", 9),
        ITEMS,
        receive("tea", "shelf", 0),
        call("delivery", place="shelf", lines=[]),
        {"do": "sell"},
    ],
)
def test_questions_and_errors_keep_redo(between):
    answers = run(receive("tea", "shelf", 2), UNDO, between, REDO, stock("tea"))
    assert answers[3:] == [redone("receive"), places(shelf=2)]


def test_a_change_that_fails_halfway_keeps_redo():
    lines = [{"item": "jam", "count": 1}, {"item": "tea", "count": 9}]
    answers = run(
        call("limit", place="shelf", count=5),
        receive("tea", "shelf", 2),
        UNDO,
        call("delivery", place="shelf", lines=lines),
        REDO,
        ITEMS,
    )
    assert answers[-2:] == [redone("receive"), in_all(("tea", 2))]


def test_a_new_change_ends_redo():
    answers = run(
        receive("tea", "shelf", 2),
        receive("tea", "shelf", 3),
        UNDO,
        UNDO,
        receive("jam", "shelf", 1),
        REDO,
        place("shelf"),
    )
    assert answers[-2:] == [NOTHING, at_place(("jam", 1))]


def test_redo_tells_what_becomes_low():
    answers = run(
        call("minimum", item="tea", count=3),
        receive("tea", "shelf", 5),
        take("tea", "shelf", 4),
        UNDO,
        REDO,
    )
    assert answers[-1] == {"ok": {"redone": "take"}, "low": ["tea"]}


def test_redo_has_no_fields_and_is_spelled_exactly():
    answers = run(receive("tea", "shelf", 1), UNDO, {**REDO, "item": "?"})
    assert answers[2] == redone("receive")
    assert run({"do": "Redo"}) == [UNKNOWN]
