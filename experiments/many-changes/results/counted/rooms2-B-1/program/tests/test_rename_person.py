from conftest import move, refused


def book(send, person, start, **fields):
    return send("book", room="blue", start=start, end=start + 60,
                person=person, **fields)


def rename(send, person="ann", name="anna"):
    return send("rename_person", person=person, name=name)


def persons_of(send, command):
    return [each["person"] for each in send(command, room="blue")[command]]


def message_numbers(send, person):
    return [each["booking"]
            for each in send("messages", person=person)["messages"]]


def quota_of(send, person):
    """Read the quota by setting it to none."""
    return send("set_quota", person=person, minutes=None)["before"]


def test_bookings_waiting_messages_and_quota_get_the_new_name(blue):
    blue("set_quota", person="ann", minutes=600)
    book(blue, "ann", 540)
    book(blue, "ann", 540, wait=True)
    assert rename(blue) == {"ok": True}
    assert persons_of(blue, "bookings") == ["anna"]
    assert persons_of(blue, "waiting") == ["anna"]
    assert message_numbers(blue, "anna") == [1]
    assert message_numbers(blue, "ann") == []
    assert quota_of(blue, "anna") == 600
    assert quota_of(blue, "ann") is None


def test_merged_messages_are_in_the_order_sent(blue):
    book(blue, "ann", 0)
    book(blue, "anna", 100)
    book(blue, "ann", 200)
    move(blue, 300, 360, booking=2)
    rename(blue)
    assert message_numbers(blue, "anna") == [1, 2, 3, 2]


def test_merged_persons_count_together(blue):
    book(blue, "ann", 0)
    book(blue, "anna", 100)
    rename(blue)
    assert book(blue, "anna", 200)["minutes"] == 180


def test_quota_of_the_new_name_stays(blue):
    blue("set_quota", person="ann", minutes=600)
    blue("set_quota", person="anna", minutes=0)
    rename(blue)
    assert quota_of(blue, "anna") == 0


def test_old_quota_counts_when_the_new_name_has_none(blue):
    blue("set_quota", person="ann", minutes=60)
    book(blue, "anna", 0)
    quota_of(blue, "anna")
    rename(blue)
    assert book(blue, "anna", 100) == refused("over_quota")


def test_unknown_person_or_same_name_changes_nothing(blue):
    blue("set_quota", person="anna", minutes=600)
    book(blue, "anna", 0)
    assert rename(blue, "nobody", "anna") == {"ok": True}
    assert rename(blue, "anna", "anna") == {"ok": True}
    assert persons_of(blue, "bookings") == ["anna"]
    assert message_numbers(blue, "anna") == [1]
    assert quota_of(blue, "anna") == 600


def test_old_name_used_again_is_a_new_person(blue):
    book(blue, "ann", 0)
    rename(blue)
    assert book(blue, "ann", 100)["minutes"] == 60
    assert message_numbers(blue, "ann") == [2]


def test_waiting_requests_are_tried_with_the_merged_quota(blue):
    blue("set_quota", person="ann", minutes=0)
    blue("set_quota", person="anna", minutes=600)
    book(blue, "bob", 0)
    blue("set_quota", person="ann", minutes=60)
    book(blue, "ann", 0, wait=True)
    blue("set_quota", person="ann", minutes=0)
    blue("cancel", booking=1)
    assert persons_of(blue, "waiting") == ["ann"]
    rename(blue)
    assert persons_of(blue, "bookings") == ["anna"]
    assert message_numbers(blue, "anna") == [2]


def test_started_and_confirmed_bookings_are_renamed_and_stay_confirmed(blue):
    book(blue, "ann", 0)
    book(blue, "ann", 100)
    blue("confirm", booking=2)
    blue("set_confirm", minutes=1000)
    blue("now", time=50)
    rename(blue)
    blue("now", time=50)
    assert persons_of(blue, "bookings") == ["anna", "anna"]
    assert message_numbers(blue, "anna") == [1, 2]
