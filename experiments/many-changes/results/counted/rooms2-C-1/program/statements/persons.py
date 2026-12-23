from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}
WAITING = {"do": "waiting", "room": "blue"}


def book(start, end, person="ann", **more):
    return {"do": "book", "room": "blue", "start": start, "end": end, "person": person, **more}


def rename(person="ann", name="anna"):
    return {"do": "rename_person", "person": person, "name": name}


def messages(person):
    return {"do": "messages", "person": person}


def set_quota(person, minutes):
    return {"do": "set_quota", "person": person, "minutes": minutes}


def persons(answer, field="bookings"):
    return [b["person"] for b in answer[field]]


def numbers(answer):
    return [m["booking"] for m in answer["messages"]]


def quotas(run, *commands):
    """The quotas of `ann` and `anna` after the commands."""
    asked = [set_quota("ann", None), set_quota("anna", None)]
    return [a["before"]["minutes"] for a in run([*commands, *asked])[-2:]]


renaming = statement("rename_person", (
    "`rename_person` with `person` and `name` gives the person called `person` the new name `name` and answers with nothing "
    "but `ok`. Both fields must be there, otherwise `bad_value`; like the `person` of `book`, each may be any JSON value and "
    "is compared exactly as given. All bookings (also those that started before now) and all waiting requests of `person` "
    "become those of `name`, keeping their numbers, room, times, `people`, series and confirmation, and so do all messages "
    "sent to `person`. When `name` already belongs to someone, the two become one person: the messages of both are listed in "
    "the order in which they were sent. The quota of `name` stays; only when it has none does the quota of `person` become "
    "its quota. `person` is left with no bookings, waiting requests, messages or quota. It sends no message and needs no "
    "quota to be kept: after it a person may have more booked than their quota, and nothing is cancelled. A `person` nobody "
    "heard of has nothing to hand over, so the command is accepted and changes nothing; so is one whose `name` equals "
    "`person`."))


@renaming.case()
def bookings_and_waiting_requests_get_the_new_name(run):
    got = run([ADD, book(0, 10), book(20, 30, "bo"), book(0, 10, wait=True), rename(), LIST, WAITING])
    assert got[-3] == {"ok": True}
    assert persons(got[-2]) == ["anna", "bo"]
    assert persons(got[-1], "waiting") == ["anna"]


@renaming.case()
def messages_of_both_are_listed_in_the_order_sent(run):
    got = run([ADD, book(0, 10), book(20, 30, "anna"), book(40, 50), rename(), messages("anna"), messages("ann")])
    assert numbers(got[-2]) == [1, 2, 3]
    assert got[-1]["messages"] == []


@renaming.case()
def the_quota_moves_to_a_name_without_one(run):
    assert quotas(run, set_quota("ann", 60), rename()) == [None, 60]
    assert quotas(run, ADD, book(0, 10, "anna"), set_quota("ann", 0), rename()) == [None, 0]


@renaming.case()
def the_quota_of_the_new_name_stays(run):
    assert quotas(run, set_quota("ann", 60), set_quota("anna", 30), rename()) == [None, 30]
    assert quotas(run, set_quota("anna", 0), rename()) == [None, 0]


@renaming.case()
def an_unheard_person_or_the_same_name_changes_nothing(run):
    given = [ADD, book(0, 10), set_quota("ann", 60)]
    assert quotas(run, *given, rename("ann", "ann")) == [60, None]
    assert quotas(run, *given, rename("zed", "ann")) == [60, None]
    got = run([*given, rename("ann", "ann"), rename("zed", "ann"), LIST, messages("ann")])
    assert [got[3], got[4], persons(got[5]), numbers(got[6])] == [{"ok": True}, {"ok": True}, ["ann"], [1]]


@renaming.case()
def both_fields_must_be_there_and_may_be_any_value(run):
    got = run([{"do": "rename_person", "person": "ann"}, {"do": "rename_person", "name": "ann"}, ADD, book(0, 10, 7),
               rename(7, None), LIST])
    assert [got[0]["error"], got[1]["error"], persons(got[-1])] == ["bad_value", "bad_value", [None]]


@renaming.case()
def a_merge_may_exceed_the_quota_and_cancels_nothing(run):
    got = run([ADD, book(0, 60), set_quota("anna", 10), rename(), LIST, book(100, 101, "anna")])
    assert persons(got[-2]) == ["anna"]
    assert got[-1]["error"] == "over_quota"


gone = standing("renamed_person_leaves_nothing", (
    "After `rename_person` to another name, until the old name is given again, every command treats it as one never used, "
    "and treats everything of that person as that of the new name. The same holds for everything later requirements keep "
    "for a person: it is handed to the new name, and where both names have it, the two are joined, or else that of the new "
    "name stays."))


@gone.case("rename_person", "book", "bookings", "waiting", "messages")
def the_old_name_starts_afresh(run):
    got = run([ADD, book(0, 10), set_quota("ann", 10), rename(), messages("ann"), book(20, 80), LIST])
    assert [got[4]["messages"], got[5]["ok"], persons(got[6])] == [[], True, ["anna", "ann"]]
    got = run([ADD, book(0, 10, "bo"), book(0, 10, wait=True), rename(), WAITING, messages("ann")])
    assert [persons(got[-2], "waiting"), got[-1]["messages"]] == [["anna"], []]


@gone.case("set_quota")
def the_quota_of_the_old_name_is_gone(run):
    assert quotas(run, set_quota("ann", 5), rename()) == [None, 5]


@gone.case("book_series", "move", "swap", "cancel", "cancel_series")
def later_messages_and_minutes_go_to_the_new_name(run):
    series = {**book(0, 10), "do": "book_series", "every": 1, "times": 2}
    move = {"do": "move", "booking": 1, "room": "blue", "start": 100, "end": 130}
    given = [ADD, series, book(200, 210, "anna"), rename(), move, {"do": "swap", "first": 1, "second": 3},
             {"do": "cancel", "booking": 3}, {"do": "cancel_series", "series": 1}]
    got = run([*given, messages("anna"), messages("ann")])
    assert [got[4]["minutes"], got[5]["minutes"]] == [50, 50]
    assert numbers(got[-2]) == [1, 2, 3, 1, 1, 3, 3, 1, 2]
    assert got[-1]["messages"] == []


for command in ("add_room", "join", "remove_room", "rooms", "usage", "free", "find", "set_hours", "set_gap", "set_confirm",
                "block", "unblock", "blocks", "now", "confirm", "cancel_waiting"):
    gone.exempt_command(command, "it names no person and answers with none")


@gone.case("rename_person", "plan")
def the_plan_shows_the_new_name(run):
    got = run([ADD, book(0, 10), rename(), {"do": "plan", "day": 0}])[-1]
    assert persons(got) == ["anna"]
