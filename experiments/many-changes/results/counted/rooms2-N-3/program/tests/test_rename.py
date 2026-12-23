from helpers import OK, refused


def book(send, start, end, person="ann", **fields):
    return send("book", room="blue", start=start, end=end, person=person,
                **fields)


def rename(send, person="ann", name="anna"):
    return send("rename_person", person=person, name=name)


def persons(send, do):
    return [entry["person"] for entry in send(do, room="blue")[do]]


def numbers_told(send, person):
    found = send("messages", person=person)["messages"]
    return [message["booking"] for message in found]


def quota(send, person):
    """Return the person's quota, which this also removes."""
    return send("set_quota", person=person, minutes=None)["before"]


def test_bookings_waiting_messages_and_quota_get_the_new_name(blue):
    blue("set_quota", person="ann", minutes=300)
    book(blue, 0, 60)
    book(blue, 0, 60, wait=True)
    assert rename(blue) == OK
    assert persons(blue, "bookings") == ["anna"]
    assert persons(blue, "waiting") == ["anna"]
    assert numbers_told(blue, "anna") == [1]
    assert numbers_told(blue, "ann") == []
    assert quota(blue, "anna") == 300
    assert quota(blue, "ann") is None


def test_started_bookings_are_renamed_too(blue):
    book(blue, 0, 60)
    blue("now", time=30)
    assert rename(blue) == OK
    assert persons(blue, "bookings") == ["anna"]


def test_merged_messages_are_in_the_order_sent(blue):
    book(blue, 0, 60)
    book(blue, 60, 120, person="anna")
    book(blue, 120, 180)
    blue("cancel", booking=2)
    rename(blue)
    assert numbers_told(blue, "anna") == [1, 2, 3, 2]


def test_quota_of_the_new_name_stays(blue):
    blue("set_quota", person="ann", minutes=300)
    blue("set_quota", person="anna", minutes=0)
    rename(blue)
    assert quota(blue, "anna") == 0


def test_old_quota_counts_when_the_new_name_has_none(blue):
    blue("set_quota", person="ann", minutes=60)
    book(blue, 0, 60, person="anna")
    rename(blue)
    assert book(blue, 60, 120, person="anna") == refused("over_quota")


def test_merged_bookings_count_together_for_the_quota(blue):
    book(blue, 0, 60)
    book(blue, 60, 120, person="anna")
    blue("set_quota", person="anna", minutes=150)
    rename(blue)
    assert book(blue, 120, 180, person="anna") == refused("over_quota")
    assert persons(blue, "bookings") == ["anna", "anna"]


def test_same_name_changes_nothing(blue):
    blue("set_quota", person="ann", minutes=300)
    book(blue, 0, 60)
    assert rename(blue, name="ann") == OK
    assert persons(blue, "bookings") == ["ann"]
    assert numbers_told(blue, "ann") == [1]
    assert quota(blue, "ann") == 300


def test_unknown_person_changes_nothing(blue):
    blue("set_quota", person="anna", minutes=300)
    book(blue, 0, 60, person="anna")
    assert rename(blue, person="zoe") == OK
    assert numbers_told(blue, "anna") == [1]
    assert quota(blue, "anna") == 300


def test_confirmed_booking_stays_confirmed(blue):
    blue("set_confirm", minutes=60)
    book(blue, 600, 660)
    blue("confirm", booking=1)
    rename(blue)
    blue("now", time=590)
    assert persons(blue, "bookings") == ["anna"]


def test_waiting_request_is_tried_after_the_merge(blue):
    book(blue, 0, 60, person="bob")
    book(blue, 0, 60, wait=True)
    blue("set_quota", person="ann", minutes=0)
    blue("set_quota", person="anna", minutes=60)
    blue("cancel", booking=1)
    assert persons(blue, "waiting") == ["ann"]
    rename(blue)
    assert persons(blue, "bookings") == ["anna"]
    assert numbers_told(blue, "anna") == [2]
