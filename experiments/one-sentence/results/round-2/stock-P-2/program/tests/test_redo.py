import pytest

from test_limits import full, limit
from test_low_stock import low, minimum
from test_main import NOTHING_TO_UNDO, UNDO, delivery, entry, everything
from test_main import move, order, receive, stock, take, undone
from test_prices import price
from test_returns import return_
from test_shipping import cancel, ship, show

REDO = {"do": "redo"}
NOTHING_TO_REDO = {"error": "nothing-to-redo"}


def redone(name):
    return {"ok": {"redone": name}}


def state(ask):
    """All that can be asked about, including both orders."""
    return everything(ask), ask(show(1)), ask(show(2))


def test_every_change_is_brought_back_exactly(ask):
    changes = [
        receive("tea", "shelf", 5),
        delivery("cellar", entry("tea", 2), entry("jam", 3)),
        take("tea", "shelf", 1),
        move("tea", "shelf", "cellar", 4),
        minimum("tea", 2),
        limit("shelf", 9),
        price("tea", 30),
        order("ann", entry("tea", 4), entry("jam", 1)),
        order("bob", entry("jam", 1)),
        cancel(2),
        ship(1),
        return_(1, "tea", 3, "shelf"),
    ]
    states = [state(ask)]
    for change in changes:
        assert "ok" in ask(change)
        states.append(state(ask))
    for _ in range(2):
        for change, earlier in zip(reversed(changes), reversed(states[:-1])):
            assert ask(UNDO)["ok"] == {"undone": change["do"]}
            assert state(ask) == earlier
        for change, later in zip(changes, states[1:]):
            assert ask(REDO)["ok"] == {"redone": change["do"]}
            assert state(ask) == later
        assert ask(REDO) == NOTHING_TO_REDO


def test_returned_pieces_and_order_numbers_are_brought_back(ask):
    ask(receive("tea", "shelf", 2))
    ask(order("ann", entry("tea", 2)))
    ask(ship(1))
    ask(return_(1, "tea", 1, "shelf"))
    ask(UNDO)
    ask(REDO)
    assert ask(return_(1, "tea", 2, "shelf")) == {"error": "too-many", "left": 1}
    assert ask(order("bob", entry("tea", 1))) == {"ok": {"order": 2}}


@pytest.mark.parametrize(
    "harmless",
    [
        stock("tea"),
        show(1),
        take("tea", "shelf", 9),
        take("tea", "shelf", 0),
        delivery("shelf", entry("tea", 1), entry("?", 1)),
        {"do": "sell"},
    ],
)
def test_questions_and_errors_keep_redo(ask, harmless):
    ask(receive("tea", "shelf", 2))
    ask(UNDO)
    ask(harmless)
    assert ask(REDO) == redone("receive")


@pytest.mark.parametrize(
    "change", [receive("jam", "shelf", 1), minimum("jam", 0), price("tea", 10)]
)
def test_new_change_ends_redo(ask, change):
    ask(receive("tea", "shelf", 2))
    ask(receive("tea", "shelf", 2))
    ask(UNDO)
    assert "ok" in ask(change)
    assert ask(REDO) == NOTHING_TO_REDO
    assert ask(UNDO) == undone(change["do"])
    assert ask(UNDO) == undone("receive")
    assert ask(UNDO) == NOTHING_TO_UNDO


def test_nothing_to_redo_without_undo(ask):
    assert ask(REDO) == NOTHING_TO_REDO
    ask(receive("tea", "shelf", 2))
    assert ask({**REDO, "item": "?"}) == NOTHING_TO_REDO
    assert ask(UNDO) == undone("receive")


def test_redo_is_not_stopped_by_a_limit(ask):
    ask(limit("shelf", 5))
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 9))
    ask(take("tea", "shelf", 5))
    ask(UNDO)
    ask(UNDO)
    ask(UNDO)
    assert ask(REDO) == redone("receive")
    assert ask(receive("tea", "shelf", 1)) == full(0)
    assert ask(REDO) == redone("limit")


def test_redo_over_a_limit_below_the_pieces(ask):
    ask(receive("tea", "shelf", 5))
    ask(limit("shelf", 1))
    ask(move("tea", "shelf", "cellar", 5))
    ask(UNDO)
    ask(UNDO)
    ask(UNDO)
    assert ask(REDO) == redone("receive")
    assert ask(REDO) == redone("limit")
    assert ask(REDO) == redone("move")


def test_redo_names_items_that_become_low(ask):
    ask(receive("tea", "shelf", 2))
    ask(minimum("tea", 2))
    ask(take("tea", "shelf", 1))
    ask(UNDO)
    assert ask(REDO) == low(redone("take"), "tea")


def test_undo_and_redo_of_order_and_cancel(ask):
    ask(receive("tea", "shelf", 5))
    ask(minimum("tea", 5))
    ask(order("ann", entry("tea", 1)))
    assert ask(UNDO) == undone("order")
    assert ask(REDO) == low(redone("order"), "tea")
    assert ask(cancel(1)) == {"ok": {"order": 1}}
    assert ask(UNDO) == low(undone("cancel"), "tea")
    assert ask(REDO) == redone("cancel")
