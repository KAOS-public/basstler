import pytest

import commands

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(ask, start=540, end=600, person="ann", **fields):
    return ask(
        "book", room="blue", start=start, end=end, person=person, **fields
    )


def wait(ask, start=540, end=600, person="bob", **fields):
    return book(ask, start, end, person, wait=True, **fields)


def waiting(ask, room="blue", **fields):
    return ask("waiting", room=room, **fields)["waiting"]


def holders(ask):
    listed = ask("bookings", room="blue")["bookings"]
    return [(b["booking"], b["person"]) for b in listed]


def test_taken_booking_waits_and_is_listed(blue):
    book(blue)
    assert wait(blue) == {"ok": True, "waiting": 1}
    assert wait(blue, person="cat", people=2) == {"ok": True, "waiting": 2}
    assert waiting(blue) == [
        {"waiting": 1, "start": 540, "end": 600, "person": "bob",
         "people": 1},
        {"waiting": 2, "start": 540, "end": 600, "person": "cat",
         "people": 2},
    ]
    assert [w["waiting"] for w in waiting(blue, first=1)] == [1]
    assert holders(blue) == [(1, "ann")]
    assert blue("messages", person="bob")["messages"] == []


def test_free_time_is_booked_at_once(blue):
    assert wait(blue)["booking"] == 1
    assert waiting(blue) == []


def test_without_wait_a_taken_booking_is_refused(blue):
    book(blue)
    assert book(blue, wait=False) == refused("taken")
    assert book(blue) == refused("taken")
    assert waiting(blue) == []


@pytest.mark.parametrize("value", [1, 0, "true", None])
def test_wait_must_be_true_or_false(blue, value):
    assert book(blue, wait=value) == refused("bad_value")


def test_other_errors_refuse_as_before(blue):
    book(blue)
    assert wait(blue, people=9) == refused("too_small")
    blue("set_quota", person="bob", minutes=10)
    assert wait(blue) == refused("over_quota")
    blue("set_hours", open=600, close=700)
    assert wait(blue) == refused("outside_hours")
    assert waiting(blue) == []


def test_room_of_waiting(blue):
    blue("add_room", room="red", seats=8)
    book(blue)
    wait(blue)
    assert waiting(blue, "red") == []
    assert blue("waiting", room="none") == refused("unknown_room")


def test_cancel_frees_the_place_for_the_lowest_number(blue):
    book(blue)
    wait(blue)
    wait(blue, person="cat")
    assert blue("cancel", booking=1) == OK
    assert holders(blue) == [(2, "bob")]
    assert [w["waiting"] for w in waiting(blue)] == [2]
    sent = blue("messages", person="bob")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent] == [("booked", 2)]


def test_all_that_fit_are_booked_in_order_of_numbers(blue):
    book(blue, 540, 660)
    wait(blue, 600, 660, person="bob")
    wait(blue, 540, 600, person="cat")
    blue("cancel", booking=1)
    assert holders(blue) == [(3, "cat"), (2, "bob")]
    assert waiting(blue) == []


@pytest.mark.parametrize("do, fields", [
    ("set_gap", {"room": "blue", "minutes": 0}),
    ("move", {"booking": 1, "room": "blue", "start": 700, "end": 760}),
])
def test_other_changes_let_a_request_through(blue, do, fields):
    blue("set_gap", room="blue", minutes=30)
    book(blue, 480, 530)
    assert wait(blue)["waiting"] == 1
    assert blue(do, **fields)["ok"]
    assert (2, "bob") in holders(blue)


def test_rules_hold_when_trying_again(blue):
    book(blue)
    wait(blue)
    blue("set_quota", person="bob", minutes=0)
    blue("cancel", booking=1)
    assert holders(blue) == []
    assert blue("set_quota", person="bob", minutes=60) == {
        "ok": True, "before": {"minutes": 0},
    }
    assert holders(blue) == [(2, "bob")]


def test_refused_commands_do_not_try_and_answers_come_first(
    blue, monkeypatch
):
    def failing(store, command):
        store.cancel(1)
        raise commands.Refused("bad_value")

    monkeypatch.setitem(
        commands.COMMANDS, "failing", commands.Command(failing)
    )
    book(blue)
    wait(blue)
    blue("failing")
    assert blue("nonsense") == refused("unknown_command")
    # Each look is an accepted command: it answers, then the request is tried.
    assert holders(blue) == []
    assert holders(blue) == [(2, "bob")]


def test_a_command_added_later_tries_too(blue, monkeypatch):
    def later(store, command):
        store.cancel(1)
        return {}

    monkeypatch.setitem(commands.COMMANDS, "later", commands.Command(later))
    book(blue)
    wait(blue)
    assert blue("later") == OK
    assert holders(blue) == [(2, "bob")]


def test_cancel_waiting(blue):
    book(blue)
    wait(blue)
    assert blue("cancel_waiting", waiting=1) == OK
    assert waiting(blue) == []
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    blue("cancel", booking=1)
    assert holders(blue) == []
    book(blue)
    assert wait(blue)["waiting"] == 2


def test_a_request_that_was_booked_has_ended(blue):
    book(blue)
    wait(blue)
    blue("cancel", booking=1)
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")


@pytest.mark.parametrize("number", [0, 2, "1", True, None, [1], 1.5])
def test_unknown_waiting(blue, number):
    book(blue)
    wait(blue)
    assert blue("cancel_waiting", waiting=number) == refused(
        "unknown_waiting"
    )
    assert len(waiting(blue)) == 1
