from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}


def book(start, end, room="blue"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": "ann"}


def confirm(number):
    return {"do": "confirm", "booking": number}


def set_confirm(minutes):
    return {"do": "set_confirm", "minutes": minutes}


def now(time):
    return {"do": "now", "time": time}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def numbers(answer):
    return sorted(b["booking"] for b in answer["bookings"])


confirming = statement("confirm", (
    "`confirm` with `booking` confirms the booking of that number and answers with nothing but `ok`; one that is confirmed "
    "already is accepted too. A number that is not that of an existing booking, or not a JSON integer, is `unknown_booking`; a "
    "booking that started before now is `past` (one that starts exactly now can be confirmed). It sends no message. It is "
    "accepted whether or not a time to confirm is set (see `set_confirm`), and a confirmation given while none is set counts "
    "when one is set later. A confirmation lasts until the booking gets a new room or time (see "
    "`new_place_or_time_needs_confirming`). `bookings` does not show it."))


@confirming.case()
def a_booking_can_be_confirmed_again_and_without_a_setting(run):
    got = run([ADD, book(50, 60), book(70, 80), confirm(1), confirm(1), set_confirm(100), now(0), LIST])
    assert got[3] == got[4] == {"ok": True}
    assert numbers(got[-1]) == [1]


@confirming.case()
def only_existing_bookings_can_be_confirmed(run):
    bad = [confirm(value) for value in (True, 1.0, "1", None, [1], 0, 2)]
    got = run([ADD, book(0, 10), *bad, {"do": "cancel", "booking": 1}, confirm(1)])
    assert [a.get("error") for a in got[2:9] + got[10:]] == ["unknown_booking"] * 8


setting = statement("set_confirm", (
    "`set_confirm` with `minutes` sets how long before its start a booking must be confirmed (see "
    "`unconfirmed_bookings_are_cancelled`). `minutes` must be there and be a whole number (JSON integer) of at least 1, with "
    "no upper limit, or `null` for no confirmation needed, as at the start; otherwise `bad_value`. It answers with `before`, "
    "`{\"minutes\"}`, what was valid until then (`null` for none). It cancels nothing by itself; only the next `now` does."))


@setting.case()
def bad_minutes_are_refused(run):
    bad = [set_confirm(value) for value in (0, -1, 1.5, 15.0, "15", True, False)] + [{"do": "set_confirm"}]
    got = run([*bad, set_confirm(1), set_confirm(100000000), set_confirm(None)])
    assert got[:len(bad)] == [{"ok": False, "error": "bad_value"}] * len(bad)
    assert [a["before"]["minutes"] for a in got[len(bad):]] == [None, 1, 100000000]


@setting.case()
def setting_it_cancels_nothing_until_the_next_now(run):
    got = run([ADD, book(50, 60), set_confirm(100), LIST, book(70, 80), LIST, now(0), LIST])
    assert [numbers(got[i]) for i in (3, 5, 7)] == [[1], [1, 2], []]


cancelled = statement("unconfirmed_bookings_are_cancelled", (
    "While a time to confirm is set (see `set_confirm`), each accepted `now`, also one that gives the same time again, cancels "
    "every booking, in all rooms, that is not confirmed and whose `start` is less than `minutes` after the new time: "
    "new time <= `start` < new time + `minutes`. Bookings that started before the new time stay, confirmed or not. Their "
    "persons are told `cancelled` (see `messages_about_bookings`). No other command cancels for lack of confirmation, so a "
    "booking made within that time stays until the next `now`; this also holds for one booked from a waiting request after "
    "that `now` has cancelled (see `waiting_requests_are_tried`). While `minutes` is `null`, `now` cancels nothing."))


@cancelled.case()
def exactly_those_starting_too_soon_are_cancelled(run):
    given = [book(99, 100), book(100, 110), book(199, 200), book(200, 210), book(150, 160, "red")]
    got = run([ADD, RED, *given, set_confirm(100), now(100), LIST, {**LIST, "room": "red"}])
    assert [numbers(got[-2]), numbers(got[-1])] == [[1, 4], []]


@cancelled.case()
def every_now_cancels_and_none_does_without_the_setting(run):
    got = run([ADD, book(500, 510), now(499), LIST, set_confirm(5), now(499), LIST, set_confirm(1), book(499, 500), now(499),
               LIST])
    assert [numbers(got[i]) for i in (3, 6, 10)] == [[1], [], []]
    got = run([ADD, book(500, 510), set_confirm(5), set_confirm(None), now(499), LIST])
    assert numbers(got[-1]) == [1]


again = standing("new_place_or_time_needs_confirming", (
    "A new booking, however it is made, is not confirmed. A booking that gets another room, `start` or `end`, by any command, "
    "also those added later, is not confirmed any more and must be confirmed again. One that stays in the same room at the "
    "same times, also by a `move` to where it already is, or by a refused command, keeps its confirmation."))


@again.case("book", "book_series", "cancel")
def new_bookings_are_not_confirmed(run):
    series = {**book(10, 20), "do": "book_series", "every": 1, "times": 1}
    waiting = {**book(0, 10), "wait": True}
    got = run([ADD, book(0, 10), series, confirm(1), waiting, {"do": "cancel", "booking": 1}, set_confirm(100), now(0), LIST])
    assert numbers(got[-1]) == []


@again.case("move", "confirm")
def a_move_to_another_room_or_time_needs_confirming_again(run):
    for place in ((50, 70, "blue"), (60, 60 + 10, "blue"), (50, 60, "red")):
        start = [ADD, RED, book(50, 60), confirm(1), move(1, *place), set_confirm(100), now(0)]
        got = run([*start, LIST, {**LIST, "room": "red"}])
        assert numbers(got[-2]) + numbers(got[-1]) == []
        got = run([ADD, RED, book(50, 60), move(1, *place), confirm(1), set_confirm(100), now(0), LIST, {**LIST, "room": "red"}])
        assert numbers(got[-2]) + numbers(got[-1]) == [1]


@again.case("move")
def a_move_to_the_same_place_or_a_refused_one_keeps_it(run):
    got = run([ADD, book(50, 60), book(70, 80), confirm(1), move(1, 50, 60), move(1, 70, 80), set_confirm(100), now(0), LIST])
    assert numbers(got[-1]) == [1]


@again.case("swap")
def both_swapped_bookings_need_confirming_again(run):
    given = [ADD, book(50, 60), book(70, 80), confirm(1), confirm(2)]
    swap = {"do": "swap", "first": 1, "second": 2}
    got = run([*given, swap, set_confirm(100), now(0), LIST])
    assert numbers(got[-1]) == []
    quota = {"do": "set_quota", "person": "ann", "minutes": 0}
    got = run([*given, quota, swap, set_confirm(100), now(0), LIST])
    assert numbers(got[-1]) == [1, 2]


for command in ("add_room", "join", "rooms", "bookings", "free", "find", "messages", "waiting", "blocks"):
    again.exempt_command(command, "it makes no booking and changes none")
for command in ("set_hours", "set_gap", "set_quota", "set_confirm"):
    again.exempt_command(command, "it changes a setting; bookings stay where they are")
for command in ("cancel_series", "remove_room", "block", "now"):
    again.exempt_command(command, "it only removes bookings or other things and moves no booking")
for command in ("cancel_waiting", "unblock"):
    again.exempt_command(command, "it only ends something; a booking made from a waiting request after it is a new one")

again.exempt_command("usage", "it makes no booking and changes none")


@again.case("rename_person", "confirm", "book", "set_confirm", "now", "bookings")
def a_renamed_booking_keeps_its_confirmation(run):
    book = {"do": "book", "room": "blue", "start": 50, "end": 60, "person": "ann"}
    got = run([{"do": "add_room", "room": "blue", "seats": 8}, book, {"do": "confirm", "booking": 1},
               {"do": "rename_person", "person": "ann", "name": "anna"}, {"do": "set_confirm", "minutes": 100},
               {"do": "now", "time": 0}, {"do": "bookings", "room": "blue"}])
    assert [b["booking"] for b in got[-1]["bookings"]] == [1]


@again.case("book", "confirm", "swap", "plan")
def the_plan_shows_that_a_new_time_needs_confirming(run):
    swap = {"do": "swap", "first": 1, "second": 2}
    plan = {"do": "plan", "day": 0}
    given = [ADD, book(0, 10), book(20, 30), confirm(1), confirm(2), plan, swap, plan]
    got = run(given)
    assert [[b["confirmed"] for b in got[i]["bookings"]] for i in (-3, -1)] == [[True, True], [False, False]]
