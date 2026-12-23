def series(client, **values):
    given = {"room": "blue", "start": 540, "end": 600, "person": "ann"}
    return client("book_series", **{**given, "every": 7, "times": 3, **values})


def test_series_books_and_cancels(blue):
    assert series(blue) == {
        "ok": True,
        "series": 1,
        "bookings": [1, 2, 3],
        "minutes": 180,
    }
    blue("cancel", booking=2)
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert blue.error("cancel_series", series=1) == "unknown_series"


def test_refused_series_books_nothing(blue):
    blue("set_quota", person="ann", minutes=100)
    blue.book(10620, 10680, person="bob")
    assert series(blue, every=1)["error"] == "over_quota"
    assert series(blue)["error"] == "taken"
    assert blue.kinds() == []
    assert blue.book()["booking"] == 2
    assert series(blue, start=700, end=710, times=1)["series"] == 1


def test_series_leaves_started_bookings(blue):
    series(blue, times=2)
    blue("now", time=600)
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 1}
    assert blue.error("cancel_series", series=1) == "unknown_series"
    assert blue.numbers() == [1]


def test_waiting_request_is_served_when_possible(blue):
    blue.book()
    assert blue.book(person="bob", wait=True) == {"ok": True, "waiting": 1}
    assert blue.book(person="cat", wait=True) == {"ok": True, "waiting": 2}
    listed = blue("waiting", room="blue")["waiting"]
    assert [w["waiting"] for w in listed] == [2, 1]
    blue("cancel", booking=1)
    assert blue.numbers() == [2]
    assert blue.kinds("bob") == ["booked"]
    assert blue("cancel_waiting", waiting=2) == {"ok": True}
    assert blue.error("cancel_waiting", waiting=1) == "unknown_waiting"


def test_only_taken_lets_a_request_wait(blue):
    assert blue.book(people=9, wait=True)["error"] == "too_small"


def test_started_waiting_request_ends(blue):
    blue.book()
    blue.book(person="bob", wait=True)
    blue("now", time=541)
    assert blue("waiting", room="blue")["waiting"] == []
    assert blue.kinds("bob") == []


def test_any_accepted_command_serves_requests_after_answering(blue):
    blue("set_quota", person="bob", minutes=0)
    blue.book()
    blue.book(700, 760, person="bob")
    blue("set_quota", person="bob", minutes=None)
    blue.book(person="bob", wait=True)
    blue("set_quota", person="bob", minutes=0)
    blue("cancel", booking=1)
    assert blue.numbers() == []
    blue("set_quota", person="bob", minutes=60)
    assert blue.numbers() == [2]
