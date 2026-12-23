import pytest


def book(ask, start, person="ann", **fields):
    return ask(
        "book", room="blue", start=start, end=start + 60, person=person,
        **fields,
    )


def rename(ask, person="ann", name="anna"):
    return ask("rename_person", person=person, name=name)


def holders(ask, what="bookings"):
    return [e["person"] for e in ask(what, room="blue")[what]]


def sent(ask, person):
    found = ask("messages", person=person)["messages"]
    return [(m["kind"], m["booking"]) for m in found]


def quota(ask, person):
    """Return the quota of a person, which lifts it."""
    answer = ask("set_quota", person=person, minutes=None)
    return answer["before"]["minutes"]


def test_renames_bookings_waiting_messages_and_quota(blue):
    blue("set_quota", person="ann", minutes=500)
    book(blue, 0)
    book(blue, 0, wait=True)
    book(blue, 100, person="bob")
    assert rename(blue) == {"ok": True}
    assert holders(blue) == ["anna", "bob"]
    assert holders(blue, "waiting") == ["anna"]
    assert sent(blue, "anna") == [("booked", 1)]
    assert sent(blue, "ann") == []
    assert quota(blue, "anna") == 500
    assert quota(blue, "ann") is None


def test_merged_messages_are_in_the_order_of_sending(blue):
    book(blue, 0)
    book(blue, 100, person="anna")
    blue("cancel", booking=1)
    rename(blue)
    assert sent(blue, "anna") == [
        ("booked", 1), ("booked", 2), ("cancelled", 1),
    ]


@pytest.mark.parametrize("old, new, kept", [
    (100, 200, 200), (100, 0, 0), (100, None, 100), (None, 200, 200),
])
def test_quota_of_the_new_name_stays(ask, old, new, kept):
    ask("set_quota", person="ann", minutes=old)
    ask("set_quota", person="anna", minutes=new)
    rename(ask)
    assert quota(ask, "anna") == kept
    assert quota(ask, "ann") is None


def test_quota_counts_the_bookings_of_both(blue):
    book(blue, 0)
    book(blue, 100, person="anna")
    blue("set_quota", person="anna", minutes=150)
    rename(blue)
    assert holders(blue) == ["anna", "anna"]
    assert book(blue, 200, person="anna") == {
        "ok": False, "error": "over_quota",
    }


def test_waiting_that_fits_the_new_quota_is_booked_with_a_message(blue):
    blue("set_quota", person="ann", minutes=60)
    book(blue, 0, person="bob")
    book(blue, 0, wait=True)
    book(blue, 100)
    blue("cancel", booking=1)
    assert holders(blue, "waiting") == ["ann"]
    blue("set_quota", person="anna", minutes=500)
    assert holders(blue, "waiting") == ["ann"]
    rename(blue)
    assert holders(blue, "waiting") == []
    assert sent(blue, "anna") == [("booked", 2), ("booked", 3)]


def test_a_confirmed_booking_stays_confirmed(blue):
    blue("set_confirm", minutes=100)
    book(blue, 1000)
    book(blue, 2000)
    blue("confirm", booking=1)
    rename(blue)
    blue("now", time=1950)
    assert [b["booking"] for b in blue("bookings", room="blue")["bookings"]] \
        == [1]
    assert sent(blue, "anna") == [
        ("booked", 1), ("booked", 2), ("cancelled", 2),
    ]


def test_started_bookings_are_renamed_too(blue):
    book(blue, 0)
    blue("now", time=500)
    rename(blue)
    assert holders(blue) == ["anna"]
    assert sent(blue, "anna") == [("booked", 1)]


@pytest.mark.parametrize("name", ["ann", "nobody"])
def test_renaming_to_itself_or_from_an_unknown_name(blue, name):
    blue("set_quota", person="ann", minutes=90)
    book(blue, 0)
    rename(blue, person=name, name="ann")
    assert holders(blue) == ["ann"]
    assert sent(blue, "ann") == [("booked", 1)]
    assert quota(blue, "ann") == 90


def test_names_may_be_any_json_value(blue):
    book(blue, 0, person=["ann"])
    rename(blue, person=["ann"], name={"first": "ann"})
    assert holders(blue) == [{"first": "ann"}]
    assert sent(blue, {"first": "ann"}) == [("booked", 1)]
