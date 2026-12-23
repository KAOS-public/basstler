def messages(client, person="ann"):
    listed = client.ok("messages", person=person)["messages"]
    return [(m["kind"], m["booking"]) for m in listed]


def test_messages(blue):
    blue.book(100, 200)
    blue.ok("move", booking=1, room="blue", start=300, end=400)
    blue.ok("cancel", booking=1)
    assert messages(blue) == [("booked", 1), ("moved", 1), ("cancelled", 1)]
    assert blue.ok("messages", person="ann", first=1)["messages"] == [
        {"kind": "booked", "booking": 1, "room": "blue", "start": 100, "end": 200}
    ]
    assert messages(blue, "nobody") == []


def test_series(blue):
    args = {"room": "blue", "start": 540, "end": 600, "person": "ann"}
    args |= {"every": 7, "times": 3}
    assert blue.ok("book_series", **args) == {
        "series": 1, "bookings": [3, 2, 1], "minutes": 180
    }
    assert blue.error("book_series", **args) == "taken"
    assert blue.error("book_series", **{**args, "every": 0}) == "bad_value"
    blue.ok("now", time=550)
    assert blue.ok("cancel_series", series=1) == {"cancelled": 2}
    assert blue.error("cancel_series", series=1) == "unknown_series"
    assert blue.error("cancel_series", series=9) == "unknown_series"


def test_series_is_all_or_nothing_and_checks_itself(blue):
    blue.ok("set_quota", person="ann", minutes=100)
    args = {"room": "blue", "start": 0, "end": 60, "person": "ann", "every": 1}
    assert blue.error("book_series", times=10**12, **args) == "over_quota"
    assert blue.spans("bookings", room="blue") == []
    assert messages(blue) == []
    assert blue.book(0, 10)["booking"] == 1


def test_quota(blue):
    assert blue.ok("set_quota", person="ann", minutes=100) == {"before": None}
    blue.book(0, 100)
    assert blue.book_error(0, 100) == "over_quota"
    blue.book(7 * 1440, 7 * 1440 + 100)
    assert blue.ok("set_quota", person="ann", minutes=None) == {"before": 100}
    blue.book(200, 300)


def test_waiting(blue):
    blue.book(100, 200, person="bob")
    assert blue.book(100, 200, wait=True) == {"waiting": 1}
    assert blue.book(150, 250, wait=True) == {"waiting": 2}
    assert blue.book_error(100, 200, wait=True, people=9) == "too_small"
    listed = blue.ok("waiting", room="blue")["waiting"]
    assert [w["waiting"] for w in listed] == [2, 1]
    blue.ok("cancel", booking=1)
    assert messages(blue) == [("booked", 2)]
    assert [w["waiting"] for w in blue.ok("waiting", room="blue")["waiting"]] == [2]
    assert blue.ok("cancel_waiting", waiting=2) == {}
    assert blue.error("cancel_waiting", waiting=2) == "unknown_waiting"


def test_waiting_that_has_started_ends(blue):
    blue.book(100, 200)
    blue.book(100, 200, wait=True)
    blue.ok("now", time=101)
    assert blue.ok("waiting", room="blue") == {"waiting": []}


def test_swap(blue):
    blue.room("red", 2)
    blue.book(0, 60)
    blue.book(100, 130, room="red", person="bob", people=2)
    assert blue.ok("swap", first=2, second=1) == {"minutes": 90}
    assert blue.spans("bookings", room="blue") == [(0, 60)]
    assert blue.ok("bookings", room="blue")["bookings"][0]["person"] == "bob"
    assert messages(blue) == [("booked", 1), ("moved", 1)]
    assert blue.error("swap", first=1, second=1) == "bad_value"
    assert blue.error("swap", first=1, second=7) == "unknown_booking"


def test_swap_answers_with_the_earliest_error_of_both(blue):
    blue.room("tiny", 1)
    blue.book(0, 60, people=3)
    blue.book(100, 160, room="tiny")
    blue.ok("set_hours", open=50, close=1000)
    assert blue.error("swap", first=1, second=2) == "too_small"


def test_rename_merges(blue):
    blue.ok("set_quota", person="ann", minutes=500)
    blue.book(0, 10, person="bob")
    blue.book(10, 20)
    blue.book(10, 20, wait=True)
    blue.ok("rename_person", person="ann", name="bob")
    assert messages(blue, "bob") == [("booked", 1), ("booked", 2)]
    assert messages(blue) == []
    assert blue.ok("waiting", room="blue")["waiting"][0]["person"] == "bob"
    assert blue.ok("set_quota", person="bob", minutes=1) == {"before": 500}
    blue.ok("set_quota", person="ann", minutes=9)
    blue.ok("rename_person", person="ann", name="bob")
    blue.ok("rename_person", person="bob", name="bob")
    assert blue.ok("set_quota", person="bob", minutes=1) == {"before": 1}


def test_plan(blue):
    blue.room("big", 9)
    blue.book(10, 20)
    blue.book(10, 20, room="big")
    blue.book(0, 5)
    listed = blue.ok("plan")["bookings"]
    assert [b["booking"] for b in listed] == [3, 2, 1]
    assert listed[0] == {
        "booking": 3, "room": "blue", "start": 0, "end": 5,
        "person": "ann", "people": 1, "confirmed": False,
    }
