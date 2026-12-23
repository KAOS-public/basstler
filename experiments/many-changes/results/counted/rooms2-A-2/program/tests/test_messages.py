import pytest


def message(kind, booking=1, room="blue", start=540, end=600):
    return {
        "kind": kind, "booking": booking, "room": room,
        "start": start, "end": end,
    }


def book(ask, start=540, end=600, person="ann"):
    return ask("book", room="blue", start=start, end=end, person=person)


def sent(ask, person="ann", **fields):
    answer = ask("messages", person=person, **fields)
    assert answer["ok"]
    return answer["messages"]


def test_unheard_of_person_has_no_messages(ask):
    assert sent(ask) == []


def test_book_move_and_cancel_each_send_one_message_oldest_first(blue):
    blue("add_room", room="red", seats=8)
    book(blue)
    blue("move", booking=1, room="red", start=600, end=690)
    blue("cancel", booking=1)
    assert sent(blue) == [
        message("booked"),
        message("moved", room="red", start=600, end=690),
        message("cancelled", room="red", start=600, end=690),
    ]


def test_move_to_the_same_place_is_a_move(blue):
    book(blue)
    blue("move", booking=1, room="blue", start=540, end=600)
    assert sent(blue) == [message("booked"), message("moved")]


def test_messages_go_to_the_person_of_the_booking(blue):
    book(blue)
    book(blue, 600, 660, person="bob")
    assert sent(blue) == [message("booked")]
    assert sent(blue, "bob") == [
        message("booked", booking=2, start=600, end=660),
    ]


@pytest.mark.parametrize("person", [["ann"], {"name": "ann"}, 7, None])
def test_person_may_be_of_any_type(blue, person):
    book(blue, person=person)
    assert sent(blue, person) == [message("booked")]


def test_refused_and_reading_commands_send_nothing(blue):
    book(blue)
    book(blue)
    blue("move", booking=1, room="none", start=0, end=10)
    blue("cancel", booking=9)
    blue("bookings", room="blue")
    assert sent(blue) == [message("booked")]


def test_first_limits_the_messages(blue):
    book(blue)
    blue("cancel", booking=1)
    assert sent(blue, first=1) == [message("booked")]
    assert blue("messages", person="ann", first=0) == {
        "ok": False, "error": "bad_value",
    }
