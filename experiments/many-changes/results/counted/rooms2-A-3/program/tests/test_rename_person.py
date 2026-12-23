import pytest
from conftest import OK, refused


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def book(send, start=0, person="ann", room="blue", **fields):
    return send("book", room=room, start=start, end=start + 60,
                person=person, **fields)


def rename(send, person="ann", name="anna"):
    return send("rename_person", person=person, name=name)


def quota(send, person, minutes):
    return send("set_quota", person=person, minutes=minutes)["before"]


def persons(send, command="bookings", key="bookings"):
    return [entry["person"] for entry in send(command, room="blue")[key]]


def messages(send, person):
    return send("messages", person=person)["messages"]


def numbers(send, person):
    return [message["booking"] for message in messages(send, person)]


def test_bookings_and_messages_get_the_new_name(send, rooms):
    book(send)
    book(send, 100, person="bo")
    sent = messages(send, "ann")
    assert rename(send) == OK
    assert persons(send) == ["anna", "bo"]
    assert messages(send, "anna") == sent
    assert messages(send, "ann") == []


def test_waiting_requests_get_the_new_name(send, rooms):
    book(send, person="bo")
    book(send, wait=True)
    rename(send)
    assert persons(send, "waiting", "waiting") == ["anna"]
    send("cancel", booking=1)
    assert persons(send) == ["anna"]
    assert numbers(send, "anna") == [2]
    assert messages(send, "ann") == []


def test_messages_of_merged_persons_keep_the_order_of_sending(send, rooms):
    book(send, person="anna")
    book(send, 100)
    book(send, 200, person="anna")
    send("cancel", booking=1)
    rename(send)
    assert numbers(send, "anna") == [1, 2, 3, 1]


@pytest.mark.parametrize("old, new, kept", [
    (100, 200, 200), (100, 0, 0), (100, None, 100),
    (None, 200, 200), (None, None, None)])
def test_quota_of_the_new_name_stays(send, old, new, kept):
    quota(send, "ann", old)
    quota(send, "anna", new)
    rename(send)
    assert quota(send, "anna", None) == kept
    assert quota(send, "ann", None) is None


def test_merged_bookings_count_for_the_quota(send, rooms):
    quota(send, "anna", 120)
    book(send)
    book(send, 100, person="anna")
    rename(send)
    assert persons(send) == ["anna", "anna"]
    assert book(send, 200, person="anna") == refused("over_quota")
    assert book(send, 200)["ok"]


def test_waiting_request_fits_the_quota_after_renaming(send, rooms):
    quota(send, "ann", 0)
    book(send, person="bo")
    quota(send, "ann", None)
    book(send, wait=True)
    quota(send, "ann", 0)
    send("cancel", booking=1)
    quota(send, "anna", 60)
    assert persons(send) == []
    rename(send)
    assert persons(send) == ["anna"]


def test_renaming_to_the_same_name_changes_nothing(send, rooms):
    quota(send, "ann", 90)
    book(send)
    sent = messages(send, "ann")
    assert rename(send, name="ann") == OK
    assert persons(send) == ["ann"]
    assert messages(send, "ann") == sent
    assert quota(send, "ann", 90) == 90


def test_renaming_an_unknown_person_changes_nothing(send, rooms):
    quota(send, "anna", 90)
    book(send, person="anna")
    assert rename(send, person="nobody") == OK
    assert persons(send) == ["anna"]
    assert numbers(send, "anna") == [1]
    assert quota(send, "anna", 90) == 90


def test_person_that_cannot_be_hashed(send, rooms):
    book(send, person=["cy"])
    assert rename(send, person=["cy"], name={"n": "cy"}) == OK
    assert persons(send) == [{"n": "cy"}]
    assert numbers(send, {"n": "cy"}) == [1]


def test_confirmation_stays(send, rooms):
    send("set_confirm", minutes=10)
    book(send, 100)
    send("confirm", booking=1)
    rename(send)
    send("now", time=95)
    assert persons(send) == ["anna"]
