def test_hours(blue):
    assert blue.ok("set_hours", open=480, close=1080) == {
        "before": {"open": 0, "close": 1440}
    }
    assert blue.error("set_hours", open=5, close=1441) == "bad_value"
    assert blue.book_error(479, 500) == "outside_hours"
    assert blue.book_error(1000, 1081) == "outside_hours"
    blue.book(1440 + 480, 1440 + 1080)


def test_end_of_day(blue):
    blue.book(1400, 1440)
    assert blue.book_error(2800, 2900) == "outside_hours"


def test_move(blue):
    blue.room("red")
    blue.book(600, 660)
    blue.book(700, 730)
    moved = blue.ok("move", booking=1, room="blue", start=630, end=690)
    assert moved == {"minutes": 90}
    assert blue.error("move", booking=1, room="blue", start=680, end=720) == "taken"
    assert blue.spans("bookings", room="blue") == [(630, 690), (700, 730)]


def test_gap_and_free(blue):
    blue.ok("set_hours", open=480, close=1080)
    blue.book(540, 600)
    assert blue.ok("set_gap", room="blue", minutes=15) == {"before": 0}
    assert blue.book_error(610, 700) == "taken"
    assert blue.spans("free", room="blue") == [(480, 525), (615, 1080)]
    assert blue.spans("free", room="blue", day=0, first=1) == [(480, 525)]
    assert blue.error("free", room="blue", day=-1) == "bad_value"


def test_clock(blue):
    blue.book(100, 200)
    blue.ok("now", time=150)
    assert blue.error("now", time=149) == "bad_value"
    assert blue.error("cancel", booking=1) == "past"
    assert blue.error("confirm", booking=1) == "past"
    assert blue.error("move", booking=1, room="blue", start=300, end=400) == "past"
    assert blue.book_error(149, 160, people=9) == "past"
    assert blue.error("block", room="blue", start=149, end=300) == "past"
    assert blue.spans("free", room="blue") == [(200, 1440)]
    blue.ok("now", time=1500)
    assert blue.spans("free", room="blue") == [(1500, 2880)]
    assert blue.spans("free", room="blue", day=0) == []


def test_confirm(blue):
    for start in (100, 200, 300, 400):
        blue.book(start, start + 10)
    blue.ok("confirm", booking=2)
    blue.ok("confirm", booking=3)
    blue.ok("move", booking=3, room="blue", start=310, end=320)
    assert blue.ok("set_confirm", minutes=250) == {"before": None}
    assert len(blue.spans("bookings", room="blue")) == 4
    blue.ok("now", time=101)
    assert blue.spans("bookings", room="blue") == [(100, 110), (200, 210), (400, 410)]
    assert blue.error("set_confirm", minutes=0) == "bad_value"


def test_find(client):
    client.room("small", 2)
    client.room("big", 6)
    assert client.ok("find", people=2, minutes=60) == {"room": "big", "start": 0}
    client.book(0, 30, room="big")
    assert client.ok("find", people=2, minutes=60) == {"room": "small", "start": 0}
    assert client.ok("find", people=3, minutes=60) == {"room": "big", "start": 30}
    assert client.error("find", people=7, minutes=60) == "nothing_free"
    assert client.error("find", people=1, minutes=1441) == "nothing_free"
