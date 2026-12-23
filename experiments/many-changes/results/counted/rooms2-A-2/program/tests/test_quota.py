import pytest

DAY = 1440
WEEK = 7 * DAY


def refused(code):
    return {"ok": False, "error": code}


def quota(ask, minutes, person="ann"):
    return ask("set_quota", person=person, minutes=minutes)


def before(minutes):
    return {"ok": True, "before": {"minutes": minutes}}


def book(ask, start, length=60, person="ann", room="blue", **fields):
    return ask(
        "book", room=room, start=start, end=start + length, person=person,
        **fields,
    )


def move(ask, start, length=60, booking=1, room="blue"):
    return ask(
        "move", booking=booking, room=room, start=start, end=start + length
    )


def series(ask, every, times=2):
    return ask(
        "book_series", room="blue", start=0, end=60, person="ann",
        every=every, times=times,
    )


def listed(ask):
    return ask("bookings", room="blue")["bookings"]


def test_answers_the_quota_until_then(ask):
    assert quota(ask, 300) == before(None)
    assert quota(ask, 0.0) == before(300)
    assert quota(ask, None) == before(0)
    assert quota(ask, None) == before(None)


@pytest.mark.parametrize("value", [-1, 1.5, "60", True, [60]])
def test_bad_minutes(blue, value):
    quota(blue, 60)
    assert quota(blue, value) == refused("bad_value")
    assert quota(blue, None) == before(60)


def test_minutes_cannot_be_left_out(ask):
    assert ask("set_quota", person="ann") == refused("bad_value")


def test_quota_can_be_filled_but_not_exceeded(blue):
    quota(blue, 100)
    assert book(blue, 0)["ok"]
    assert book(blue, 100, 41) == refused("over_quota")
    assert book(blue, 100, 40)["ok"]


def test_refusal_uses_up_no_number(blue):
    quota(blue, 0)
    assert book(blue, 0) == refused("over_quota")
    quota(blue, None)
    assert book(blue, 0)["booking"] == 1


def test_quota_is_per_week(blue):
    quota(blue, 60)
    assert book(blue, 0)["ok"]
    assert book(blue, 6 * DAY) == refused("over_quota")
    assert book(blue, WEEK)["ok"]
    assert book(blue, 2 * WEEK - DAY) == refused("over_quota")


def test_quota_is_per_person_over_all_rooms(blue):
    blue("add_room", room="red", seats=4)
    quota(blue, 60)
    book(blue, 0)
    assert book(blue, 100, room="red") == refused("over_quota")
    assert book(blue, 100, person="bob")["ok"]


def test_person_may_be_any_json_value(blue):
    person = {"name": ["ann"]}
    quota(blue, 0, person=person)
    assert book(blue, 0, person=person) == refused("over_quota")


def test_existing_bookings_stay(blue):
    book(blue, 0)
    quota(blue, 30)
    assert len(listed(blue)) == 1
    assert book(blue, 100, 1) == refused("over_quota")
    assert move(blue, 0, 31) == refused("over_quota")
    assert move(blue, 0, 30)["ok"]


def test_move_does_not_count_the_old_time(blue):
    book(blue, 0)
    quota(blue, 60)
    assert move(blue, 30)["ok"]
    assert move(blue, WEEK)["ok"]


def test_move_into_a_full_week(blue):
    book(blue, 0)
    book(blue, WEEK)
    quota(blue, 60)
    old = listed(blue)
    assert move(blue, 100, booking=2) == refused("over_quota")
    assert listed(blue) == old


def test_series_counts_its_own_bookings(blue):
    quota(blue, 60)
    assert series(blue, every=1) == refused("over_quota")
    assert listed(blue) == []
    assert series(blue, every=7)["bookings"] == [1, 2]


def test_order_of_errors(blue):
    book(blue, 0, person="bob")
    quota(blue, 0)
    assert book(blue, 0, people=9) == refused("too_small")
    assert book(blue, DAY - 1) == refused("outside_hours")
    assert book(blue, 0) == refused("over_quota")
