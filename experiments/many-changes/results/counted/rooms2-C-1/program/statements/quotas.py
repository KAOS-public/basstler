from kit import standing, statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 8}
LIST = {"do": "bookings", "room": "blue"}
WEEK = 7 * 1440


def book(start, end, person="ann", room="blue"):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person}


def move(number, start, end, room="blue"):
    return {"do": "move", "booking": number, "room": room, "start": start, "end": end}


def series(start, end, every, times):
    return {**book(start, end), "do": "book_series", "every": every, "times": times}


def set_quota(minutes, person="ann"):
    return {"do": "set_quota", "person": person, "minutes": minutes}


def outcomes(run, *commands):
    return [a.get("error", "ok") for a in run(list(commands))]


setting = statement("set_quota", (
    "`set_quota` with `person` and `minutes` sets the quota of that person: how many minutes they can have booked in one week "
    "(see `bookings_put_only_within_quota`). `minutes` must be there and be a whole number (JSON integer) of at least 0, with "
    "no upper limit, or `null` for no limit, otherwise `bad_value`. At the start nobody has a limit. `person` is compared "
    "exactly as given to `book`; a person needs no booking to get a quota. It answers with `before`, `{\"minutes\"}`, the quota "
    "until then (`null` for none). Bookings that already exist stay as they are when a quota changes, also those that then "
    "exceed it: they are listed, keep their time taken and can be cancelled (unless `past`)."))


@setting.case()
def bad_quotas_are_refused(run):
    bad = [set_quota(value) for value in (-1, 1.5, 15.0, "15", True, False)] + [{"do": "set_quota", "person": "ann"}]
    got = run([*bad, set_quota(0), set_quota(100000000), set_quota(None)])
    assert got[:len(bad)] == [{"ok": False, "error": "bad_value"}] * len(bad)
    assert [a["before"]["minutes"] for a in got[len(bad):]] == [None, 0, 100000000]


@setting.case()
def each_person_has_their_own_quota_and_null_lifts_it(run):
    got = outcomes(run, ADD, set_quota(0), book(0, 10), book(0, 10, "Ann"), set_quota(None), book(10, 20))
    assert got[2:] == ["over_quota", "ok", "ok", "ok"]


@setting.case()
def existing_bookings_stay(run):
    got = run([ADD, book(0, 100), set_quota(10), LIST, book(200, 201), {"do": "cancel", "booking": 1}, book(200, 210)])
    assert [b["start"] for b in got[3]["bookings"]] == [0]
    assert [got[4]["error"], got[5], got[6]["ok"]] == ["over_quota", {"ok": True}, True]


kept = standing("bookings_put_only_within_quota", (
    "Weeks are counted from day 0: week w is the days 7*w up to 7*w+6, the minutes w*10080 up to (w+1)*10080. No command "
    "creates or moves a booking so that its person has more minutes than their quota (see `set_quota`) in the week of that "
    "booking; such a command is refused with `over_quota`. The minutes of a week are the sum of `end` - `start` over the "
    "person's bookings of that week, in all rooms, not cancelled, as they would be after the command (a moved booking counts "
    "only with its new time); `people` does not multiply it. Exactly the quota is accepted. So while a person is over their "
    "quota in a week, after it was lowered, no booking of theirs can be put into that week, not even by moving one within "
    "it, unless the week is then within the quota. Bookings that only stay where they are are not touched."))


@kept.case("book", "set_quota")
def book_counts_the_week_over_all_rooms(run):
    got = outcomes(run, ADD, RED, set_quota(100), book(0, 60), {**book(1440, 1480, room="red"), "people": 8}, book(2880, 2881),
                   book(2880, 2881, "bo"))
    assert got[3:] == ["ok", "ok", "over_quota", "ok"]


@kept.case("book")
def every_week_has_its_own_minutes(run):
    got = outcomes(run, ADD, set_quota(10), book(WEEK - 10, WEEK), book(WEEK, WEEK + 10), book(0, 1),
                   book(2 * WEEK - 1, 2 * WEEK), book(2 * WEEK, 2 * WEEK + 10))
    assert got[2:] == ["ok", "ok", "over_quota", "over_quota", "ok"]


@kept.case("move")
def move_counts_the_booking_only_at_its_new_time(run):
    got = outcomes(run, ADD, RED, set_quota(60), book(0, 60), move(1, 30, 90), move(1, 0, 60, "red"), move(1, 0, 61),
                   book(WEEK, WEEK + 30), move(1, WEEK + 100, WEEK + 160), move(2, 100, 130), move(1, WEEK + 100, WEEK + 130))
    assert got[4:] == ["ok", "ok", "over_quota", "ok", "over_quota", "over_quota", "ok"]


@kept.case("move", "set_quota")
def a_lowered_quota_holds_for_moves_too(run):
    got = run([ADD, book(0, 60), set_quota(30), move(1, 0, 60), LIST, move(1, 100, 130)])
    assert [got[3]["error"], got[4]["bookings"][0]["start"], got[5]["ok"]] == ["over_quota", 0, True]


@kept.case("book_series")
def a_series_counts_its_own_bookings_and_books_all_or_nothing(run):
    got = run([ADD, set_quota(20), series(0, 10, 1, 3), LIST, series(0, 10, 7, 3), series(100, 110, 1, 2)])
    assert [got[2]["error"], got[3]["bookings"]] == ["over_quota", []]
    assert got[4]["bookings"] == [1, 2, 3]
    assert got[5]["error"] == "over_quota"


for command in ("add_room", "bookings", "rooms", "free", "messages"):
    kept.exempt_command(command, "it makes and moves no booking")
kept.exempt_command("cancel", "it only removes a booking")
kept.exempt_command("cancel_series", "it only removes bookings")
kept.exempt_command("set_hours", "it changes the hours and moves no booking")
kept.exempt_command("set_gap", "it changes a gap and moves no booking")

kept.exempt_command("waiting", "it makes and moves no booking of its own")
kept.exempt_command("cancel_waiting", "it makes and moves no booking of its own")

kept.exempt_command("block", "it makes and moves no booking of its own")
kept.exempt_command("unblock", "it makes and moves no booking of its own")
kept.exempt_command("blocks", "it makes and moves no booking of its own")
kept.exempt_command("remove_room", "it only removes bookings and a room")


def swap(first, second):
    return {"do": "swap", "first": first, "second": second}


@kept.case("swap", "set_quota")
def swap_counts_the_week_as_it_is_after_it(run):
    got = outcomes(run, ADD, RED, book(0, 60), book(100, 110, "bo"), set_quota(60), set_quota(30, "bo"), swap(1, 2),
                   set_quota(None, "bo"), swap(1, 2))
    assert [got[6], got[8]] == ["over_quota", "ok"]
    got = outcomes(run, ADD, book(0, 30), book(WEEK, WEEK + 30), set_quota(30), swap(1, 2))
    assert got[-1] == "ok"


kept.exempt_command("find", "it makes and moves no booking")


kept.exempt_command("join", "it makes and moves no booking")


kept.exempt_command("now", "it makes and moves no booking")


kept.exempt_command("confirm", "it makes and moves no booking")
kept.exempt_command("set_confirm", "it makes and moves no booking")

kept.exempt_command("usage", "it makes and moves no booking")


kept.exempt_command("rename_person", "it creates and moves no booking; joining two persons may leave more than the quota, as `rename_person` says")


kept.exempt_command("plan", "it makes and moves no booking")
