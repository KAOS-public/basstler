from kit import standing, statement
from shared import PLAN

from shared import (ADD, BOOK, CANCEL, CANCEL_SERIES, LIST, MOVE, OK, QUOTA, RENAME, SERIES, WAIT, WAITING, booked, refused,
                    request, waits)

LATE = {**BOOK, "start": 700, "end": 800}


def messages(person):
    return {"do": "messages", "person": person}


def told(answer):
    return [(m["kind"], m["booking"]) for m in answer["messages"]]


def persons(answer):
    return [b["person"] for b in answer["bookings"]]


def limit(minutes, person="ann"):
    return {**QUOTA, "person": person, "minutes": minutes}


renaming = statement(
    "rename_person",
    "`rename_person` gives the person `person` the new name `name` (see `renaming_reaches_everything`) and answers with "
    "no field of its own. Both are read like every `person`: any JSON value, the same person when equal (for strings "
    "exactly, upper and lower case differ, blanks count). A missing `person` is taken as null. A missing `name` is "
    "`bad_value`, its only error; a `name` that is null is accepted. A person nobody heard of can be renamed, which is "
    "no error. When `name` is the person themself, nothing changes. It sends no message. Bookings keep their numbers, "
    "places, times, people, series and confirmations; waiting requests keep their numbers.",
)


@renaming.case()
def a_missing_name_is_refused_and_changes_nothing(run):
    answers = run([ADD, BOOK, {"do": "rename_person", "person": "ann"}, LIST])
    assert answers[2] == refused("bad_value") and persons(answers[3]) == ["ann"]


@renaming.case()
def any_value_is_a_name_and_a_missing_person_is_null(run):
    given = [ADD, BOOK, {**RENAME, "name": None}, LIST, {"do": "rename_person", "name": ["a"]}, LIST]
    answers = run(given)
    assert persons(answers[3]) == [None] and persons(answers[5]) == [["a"]]


@renaming.case()
def only_exactly_that_person_is_renamed(run):
    others = [{**BOOK, "start": 600 + 60 * i, "end": 660 + 60 * i, "person": p} for i, p in enumerate(["Ann", " ann "])]
    answers = run([ADD, BOOK, *others, RENAME, LIST])
    assert answers[4] == OK and persons(answers[5]) == ["anna", "Ann", " ann "]


@renaming.case()
def an_unknown_person_or_the_same_name_changes_nothing(run):
    given = [ADD, BOOK, limit(60), {**RENAME, "person": "eve", "name": "ann"}, {**RENAME, "name": "ann"}, LIST,
             messages("ann"), limit(None)]
    answers = run(given)
    assert answers[3:5] == [OK, OK] and persons(answers[5]) == ["ann"] and told(answers[6]) == [("booked", 1)]
    assert answers[7] == {"ok": True, "before": 60}


merging = statement(
    "renaming_to_a_name_in_use",
    "When `rename_person` gives a name that already belongs to someone, the two become one person, who has the bookings, "
    "waiting requests and messages of both. `messages` lists the messages of both in the order in which they were sent. "
    "The quota of `name` stays; only when `name` has none (never set, or null) does the quota of `person` count. The one "
    "person counts the minutes of both for the quota and in `minutes`. Bookings that exist stay, also when they are then "
    "over the quota.",
)


@merging.case()
def messages_of_both_are_listed_as_sent(run):
    anna = {**LATE, "person": "anna"}
    answers = run([ADD, BOOK, anna, MOVE, CANCEL, RENAME, messages("anna"), messages("ann")])
    assert told(answers[6]) == [("booked", 1), ("booked", 2), ("moved", 1), ("cancelled", 1)]
    assert told(answers[7]) == []


@merging.case()
def the_quota_of_the_new_name_stays(run):
    answers = run([limit(10), limit(20, "anna"), RENAME, limit(None, "anna"), limit(None)])
    assert [a["before"] for a in answers[3:]] == [20, None]


@merging.case()
def the_old_quota_counts_when_the_new_name_has_none(run):
    for before in ([], [limit(None, "anna")]):
        answers = run([limit(10), *before, RENAME, limit(None, "anna")])
        assert answers[-1] == {"ok": True, "before": 10}


@merging.case()
def both_count_together_and_bookings_over_the_quota_stay(run):
    anna = {**LATE, "person": "anna"}
    third = {**BOOK, "start": 900, "end": 901, "person": "anna"}
    answers = run([ADD, BOOK, anna, limit(100), RENAME, LIST, third, limit(161, "anna"), third])
    assert persons(answers[5]) == ["anna", "anna"] and answers[6] == refused("over_quota")
    assert answers[8] == booked(3, 161)


everywhere = standing(
    "renaming_reaches_everything",
    "Whatever is kept under a person's name, also what commands added later keep, goes to the new name when the person "
    "is renamed (see `rename_person`): bookings, also those that have started, waiting requests, messages sent before, "
    "also of bookings that are gone, and the quota. The old name is then unknown: it has none of these, and when it is "
    "used again it is a new person. In the program `rename_person` of the store renames all that is kept by person.",
)


@everywhere.case("rename_person", "book", "set_quota")
def all_goes_to_the_new_name_and_the_old_one_is_new_again(run):
    given = [ADD, BOOK, WAIT, limit(60), RENAME, LIST, WAITING, messages("anna"), messages("ann"), limit(None),
             {**LATE, "person": "ann"}, limit(None, "anna")]
    answers = run(given)
    assert answers[2] == waits(1) and persons(answers[5]) == ["anna"]
    assert answers[6]["waiting"] == [request(1, person="anna")]
    assert told(answers[7]) == [("booked", 1)] and told(answers[8]) == []
    assert answers[9] == {"ok": True, "before": None} and answers[10] == booked(2, 100)
    assert answers[11] == {"ok": True, "before": 60}


@everywhere.case("book_series", "cancel", "cancel_series", "messages")
def messages_of_gone_bookings_go_along(run):
    answers = run([ADD, SERIES, CANCEL, CANCEL_SERIES, RENAME, messages("anna"), messages("ann")])
    assert len(answers[5]["messages"]) == 6 and told(answers[6]) == []


for command in ("add_room", "join", "remove_room", "move", "swap", "confirm", "cancel_waiting", "block", "unblock", "now"):
    everywhere.exempt_command(command, "it keeps nothing new under a person's name")
for command in ("set_hours", "set_gap", "set_confirm"):
    everywhere.exempt_command(command, "it sets a rule that is not about a person")
for command in ("bookings", "rooms", "usage", "free", "find", "waiting", "blocks"):
    everywhere.exempt_command(command, "it only reads")


@everywhere.case("plan", "rename_person")
def plan_shows_the_new_name(run):
    answers = run([ADD, BOOK, RENAME, PLAN])
    assert [b["person"] for b in answers[-1]["bookings"]] == ["anna"]
