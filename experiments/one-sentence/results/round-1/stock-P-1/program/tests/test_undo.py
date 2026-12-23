"""Taking changes back: the command undo."""

import pytest
from test_listings import ITEMS, at_place, in_all, place
from test_main import UNKNOWN, move, places, receive, run, short_of, stock, take

UNDO = {"do": "undo"}
NOTHING = {"error": "nothing-to-undo"}


def undone(command):
    return {"ok": {"undone": command}}


def test_nothing_to_undo_at_the_start():
    assert run(UNDO, UNDO) == [NOTHING, NOTHING]


def test_undo_receive():
    answers = run(receive("tea", "shelf", 5), UNDO, stock("tea"), ITEMS, UNDO)
    assert answers[1:] == [undone("receive"), places(), in_all(), NOTHING]


def test_undo_take():
    answers = run(
        receive("tea", "shelf", 5), take("tea", "shelf", 5), UNDO, stock("tea")
    )
    assert answers[2:] == [undone("take"), places(shelf=5)]


@pytest.mark.parametrize("before", [0, 4])
def test_undo_move(before):
    setup = [receive("tea", "shelf", 3)]
    if before:
        setup.append(receive("tea", "cellar", before))
    answers = run(
        *setup,
        move("tea", "shelf", "cellar", 3),
        UNDO,
        stock("tea"),
        place("cellar"),
    )
    cellar = {"cellar": before} if before else {}
    listed = [("tea", before)] if before else []
    assert answers[-3:] == [
        undone("move"),
        places(shelf=3, **cellar),
        at_place(*listed),
    ]


def test_undo_goes_back_to_the_start():
    changes = [
        receive("tea", "shelf", 5),
        receive("tea", "shelf", 2),
        move("tea", "shelf", "cellar", 4),
        take("tea", "cellar", 1),
    ]
    steps_back = [request for _ in changes for request in (UNDO, stock("tea"))]
    answers = run(*changes, *steps_back, UNDO)
    assert answers[len(changes) :] == [
        undone("take"),
        places(cellar=4, shelf=3),
        undone("move"),
        places(shelf=7),
        undone("receive"),
        places(shelf=5),
        undone("receive"),
        places(),
        NOTHING,
    ]


@pytest.mark.parametrize(
    "passed_over",
    [
        stock("tea"),
        place("shelf"),
        ITEMS,
        take("tea", "shelf", 9),
        move("tea", "shelf", "shelf", 1),
        move("tea", "cellar", "shelf", 1),
        receive("tea", "shelf", 0),
        receive("?", "shelf", 1),
        {"do": "sell"},
    ],
)
def test_questions_and_errors_are_passed_over(passed_over):
    answers = run(receive("tea", "shelf", 2), passed_over, UNDO, stock("tea"), UNDO)
    assert answers[2:] == [undone("receive"), places(), NOTHING]


def test_changes_after_an_undo():
    answers = run(
        receive("tea", "shelf", 2),
        receive("tea", "shelf", 3),
        UNDO,
        take("tea", "shelf", 3),
        take("tea", "shelf", 1),
        UNDO,
        UNDO,
        UNDO,
        stock("tea"),
    )
    assert answers[3:] == [
        short_of(2),
        {"ok": {"count": 1}},
        undone("take"),
        undone("receive"),
        NOTHING,
        places(),
    ]


def test_many_changes():
    count = 2000
    changes = [receive(f"item{n}", "shelf", 1) for n in range(count)]
    answers = run(*changes, *[UNDO] * count, ITEMS, UNDO)
    assert answers[count:] == [undone("receive")] * count + [in_all(), NOTHING]


def test_undo_has_no_fields():
    answers = run(receive("tea", "shelf", 1), {**UNDO, "item": "?", "count": 0})
    assert answers[1] == undone("receive")


def test_undo_is_spelled_exactly():
    assert run({"do": "Undo"}) == [UNKNOWN]
