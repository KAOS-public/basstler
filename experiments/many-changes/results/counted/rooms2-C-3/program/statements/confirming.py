from kit import standing, statement

from shared import (ADD, BLOCK, BOOK, CANCEL, CONFIRM, IN_TIME, LIST, MOVE, OK, PLAN, SERIES, SWAP, WAIT, WAITING, at, booked, made,
                    refused, waits)

DAY = 1440
MESSAGES = {"do": "messages", "person": "ann"}
LATE = {**BOOK, "start": 700, "end": 800}


def numbers(answer):
    return [b["booking"] for b in answer["bookings"]]


def told(answer):
    return [(m["kind"], m["booking"]) for m in answer["messages"]]


confirming = statement(
    "confirm",
    "`confirm` confirms the booking with the number `booking` and answers with no field of its own. A booking that is "
    "confirmed already is accepted again. It can be confirmed at any time before it starts, also while no confirmation "
    "is needed (see `set_confirm`), and then stays confirmed when one is needed later. A number that no booking has, or "
    "whose booking was cancelled, is `unknown_booking`, as is a `booking` that is not a JSON integer or is missing. A "
    "booking that started before the present time is refused with `past`. `confirm` sends no message.",
)


@confirming.case()
def a_booking_can_be_confirmed_again_and_sends_no_message(run):
    answers = run([ADD, BOOK, CONFIRM, CONFIRM, MESSAGES])
    assert answers[2:4] == [OK, OK] and told(answers[4]) == [("booked", 1)]


@confirming.case()
def only_an_existing_booking_that_has_not_started_is_confirmed(run):
    wrong = [{**CONFIRM, "booking": n} for n in (9, True, 1.0, "1", None)] + [{"do": "confirm"}]
    answers = run([ADD, BOOK, *wrong, at(540), CONFIRM, at(541), CONFIRM])
    assert answers[2:8] == [refused("unknown_booking")] * 6
    assert answers[9] == OK and answers[11] == refused("past")


@confirming.case()
def a_confirmation_given_before_it_is_needed_counts(run):
    assert numbers(run([ADD, BOOK, CONFIRM, IN_TIME, at(500), LIST])[-1]) == [1]


setting = statement(
    "set_confirm",
    "`set_confirm` sets how many minutes before its start a booking must be confirmed (see "
    "`unconfirmed_bookings_are_cancelled`) to `minutes`: a JSON integer of at least 1 (true, 120.0 and \"120\" are not), "
    "or null when no confirmation is needed, as at the start; otherwise, also when the field is missing, `bad_value`, "
    "and the value stays. It answers with `before`, the value until then. It cancels nothing by itself.",
)


@setting.case()
def wrong_values_are_refused_and_change_nothing(run):
    wrong = [{**IN_TIME, "minutes": n} for n in (0, -1, 1.5, 120.0, "120", True)] + [{"do": "set_confirm"}]
    answers = run([IN_TIME, *wrong, {**IN_TIME, "minutes": 1}, {**IN_TIME, "minutes": None}, IN_TIME])
    assert answers[1:-3] == [refused("bad_value")] * len(wrong)
    assert [a["before"] for a in (answers[0], *answers[-3:])] == [None, 120, 1, None]


@setting.case()
def setting_it_cancels_nothing_until_the_time_is_told(run):
    answers = run([ADD, BOOK, at(500), IN_TIME, LIST, at(500), LIST])
    assert numbers(answers[4]) == [1] and numbers(answers[6]) == []


cancelling = statement(
    "unconfirmed_bookings_are_cancelled",
    "While `set_confirm` has set minutes, each accepted `now`, also one that tells the same time again, cancels every "
    "booking, in all rooms, that is not confirmed (see `confirm`) and whose start is at least the new time and less than "
    "the new time plus those minutes, each with the message `cancelled`. Bookings that started before the new time stay. "
    "Only `now` cancels for this reason: a booking made or moved to a time that close stays until the next `now`. That "
    "also holds for a waiting request booked in the round after that `now` (see "
    "`waiting_is_tried_after_every_command`). While the value is null nothing is cancelled for this reason.",
)


@cancelling.case()
def exactly_the_close_unconfirmed_ones_are_cancelled(run):
    made_ = [{**BOOK, "start": s, "end": s + 1} for s in (99, 100, 219, 220)]
    answers = run([ADD, *made_, IN_TIME, at(100), LIST, MESSAGES])
    assert numbers(answers[-2]) == [1, 4] and told(answers[-1])[4:] == [("cancelled", 2), ("cancelled", 3)]


@cancelling.case()
def confirmed_bookings_stay_and_nothing_is_cancelled_when_not_needed(run):
    assert numbers(run([ADD, BOOK, LATE, CONFIRM, IN_TIME, at(600), LIST])[-1]) == [1]
    assert numbers(run([ADD, BOOK, IN_TIME, {**IN_TIME, "minutes": None}, at(500), LIST])[-1]) == [1]


@cancelling.case()
def a_late_booking_stays_until_the_next_now(run):
    answers = run([ADD, IN_TIME, at(500), BOOK, LIST, at(500), LIST])
    assert numbers(answers[4]) == [1] and numbers(answers[6]) == []


@cancelling.case()
def a_request_booked_after_now_stays_until_the_next_one(run):
    given = [ADD, BOOK, WAIT, IN_TIME, at(500), LIST, WAITING, at(500), LIST]
    answers = run(given)
    assert numbers(answers[5]) == [2] and answers[6]["waiting"] == [] and numbers(answers[8]) == []


again = standing(
    "new_place_or_time_needs_confirming_again",
    "A new booking is not confirmed, also one of a series or made from a waiting request; only `confirm` confirms one. A "
    "booking that gets a new room, start or end by any command, also one added later, is not confirmed any more. A "
    "command that leaves all three as they are, such as a `move` to where the booking is, keeps the confirmation, as "
    "does a refused command.",
)


def left_after_now(run, *changes):
    """The bookings of the room blue that a `now` shortly before 700 leaves, after booking 1 was confirmed."""
    return numbers(run([ADD, BOOK, CONFIRM, *changes, IN_TIME, at(530), LIST])[-1])


@again.case("move")
def a_moved_booking_must_be_confirmed_again(run):
    assert left_after_now(run, MOVE) == []
    assert left_after_now(run, {**MOVE, "start": 540}) == []
    assert left_after_now(run, {**MOVE, "start": 540, "end": 600}) == [1]
    red = [{**ADD, "room": "red"}, {**MOVE, "room": "red", "start": 540, "end": 600}]
    answers = run([ADD, BOOK, CONFIRM, *red, IN_TIME, at(530), {**LIST, "room": "red"}])
    assert numbers(answers[-1]) == []
    assert left_after_now(run, MOVE, CONFIRM) == [1]


@again.case("swap")
def swapped_bookings_must_be_confirmed_again(run):
    other = {**BOOK, "start": 600, "end": 660}
    confirmed = [other, {**CONFIRM, "booking": 2}]
    assert left_after_now(run, *confirmed, SWAP) == []
    assert left_after_now(run, *confirmed) == [1, 2]
    refused_swap = [other, {**CONFIRM, "booking": 2}, {"do": "set_quota", "person": "ann", "minutes": 0}, SWAP]
    assert left_after_now(run, *refused_swap) == [1, 2]


@again.case("book", "book_series", "confirm")
def new_bookings_are_not_confirmed(run):
    series = {**SERIES, "start": 600, "end": 660, "times": 1}
    assert left_after_now(run, {**BOOK, "start": 600, "end": 630}, series) == [1]


for command in ("add_room", "join", "rooms", "bookings", "free", "find", "messages", "waiting", "blocks"):
    again.exempt_command(command, "it gives no booking a place or time and confirms none")
for command in ("cancel", "cancel_series", "cancel_waiting", "remove_room", "block", "unblock", "now"):
    again.exempt_command(command, "it at most ends things and gives no booking a new place or time")
for command in ("set_hours", "set_gap", "set_quota", "set_confirm"):
    again.exempt_command(command, "it sets a rule and leaves all bookings as they are")


again.exempt_command("usage", "it gives no booking a place or time and confirms none")


@again.case("rename_person")
def a_renamed_booking_stays_confirmed(run):
    assert left_after_now(run, {"do": "rename_person", "person": "ann", "name": "anna"}) == [1]


@again.case("plan", "confirm", "move")
def plan_shows_which_bookings_are_confirmed(run):
    answers = run([ADD, BOOK, PLAN, CONFIRM, PLAN, MOVE, PLAN])
    assert [answers[i]["bookings"][0]["confirmed"] for i in (2, 4, 6)] == [False, True, False]
