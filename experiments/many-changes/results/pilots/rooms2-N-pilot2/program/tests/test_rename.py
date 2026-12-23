import pytest

OK = {"ok": True}


def book(run, person, start, room="blue", **more):
    return run("book", room=room, start=start, end=start + 60, person=person,
               **more)


def rename(run, person="ann", name="anna"):
    return run("rename_person", person=person, name=name)


def persons(run, what, room="blue"):
    return [entry["person"] for entry in run(what, room=room)[what]]


def sent(run, person):
    return [(m["kind"], m["booking"])
            for m in run("messages", person=person)["messages"]]


def quota_of(run, person):
    return run("set_quota", person=person, minutes=None)["before"]


def test_bookings_waiting_and_messages_get_the_new_name(run):
    book(run, "ann", 100)
    book(run, "bob", 200)
    book(run, "ann", 100, wait=True)
    assert rename(run) == OK
    assert persons(run, "bookings") == ["anna", "bob"]
    assert persons(run, "waiting") == ["anna"]
    assert sent(run, "anna") == [("booked", 1)]
    assert sent(run, "ann") == []
    assert sent(run, "bob") == [("booked", 2)]


def test_messages_of_both_stay_in_the_order_of_sending(run):
    book(run, "anna", 100)
    book(run, "ann", 200)
    run("cancel", booking=1)
    rename(run)
    assert sent(run, "anna") == [
        ("booked", 1), ("booked", 2), ("cancelled", 1)]


@pytest.mark.parametrize("old,new,kept", [
    (100, 200, 200), (100, None, 100), (None, 200, 200), (100, 0, 0),
    (None, None, None),
])
def test_quota(run, old, new, kept):
    run("set_quota", person="ann", minutes=old)
    run("set_quota", person="anna", minutes=new)
    rename(run)
    assert quota_of(run, "anna") == kept
    assert quota_of(run, "ann") is None


def test_renaming_to_the_same_name_changes_nothing(run):
    run("set_quota", person="ann", minutes=100)
    book(run, "ann", 100)
    assert rename(run, name="ann") == OK
    assert persons(run, "bookings") == ["ann"]
    assert sent(run, "ann") == [("booked", 1)]
    assert quota_of(run, "ann") == 100


def test_renaming_an_unknown_person_changes_nothing(run):
    run("set_quota", person="anna", minutes=100)
    book(run, "anna", 100)
    assert rename(run, person="nobody") == OK
    assert persons(run, "bookings") == ["anna"]
    assert quota_of(run, "anna") == 100


def test_the_two_share_one_quota_and_existing_bookings_stay(run):
    run("set_quota", person="anna", minutes=60)
    book(run, "anna", 100)
    book(run, "ann", 200)
    rename(run)
    assert persons(run, "bookings") == ["anna", "anna"]
    assert book(run, "anna", 300) == {"ok": False, "error": "over_quota"}


def test_a_waiting_request_is_tried_under_the_new_quota(run):
    run("set_quota", person="ann", minutes=60)
    book(run, "bob", 100)
    book(run, "ann", 100, wait=True)
    book(run, "ann", 300)
    run("cancel", booking=1)
    assert persons(run, "waiting") == ["ann"]
    run("set_quota", person="anna", minutes=500)
    rename(run)
    assert persons(run, "waiting") == []
    assert persons(run, "bookings") == ["anna", "anna"]


def test_started_and_confirmed_bookings_and_series(run):
    book(run, "ann", 100)
    run("book_series", room="blue", start=600, end=660, person="ann",
        every=1, times=2)
    run("confirm", booking=2)
    run("confirm", booking=3)
    run("now", time=150)
    rename(run)
    assert persons(run, "bookings") == ["anna"] * 3
    run("set_confirm", minutes=5000)
    run("now", time=151)
    assert persons(run, "bookings") == ["anna"] * 3
    assert run("cancel_series", series=1) == {"ok": True, "cancelled": 2}
