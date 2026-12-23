def stretches(client, **values):
    answer = client("free", room="blue", **values)
    return [(s["start"], s["end"]) for s in answer["free"]]


def test_free_respects_hours_gaps_blocks_and_clock(blue):
    blue("set_hours", open=480, close=1080)
    blue("set_gap", room="blue", minutes=10)
    blue.book()
    blue("block", room="blue", start=700, end=800)
    assert stretches(blue) == [(480, 530), (610, 690), (810, 1080)]
    blue("now", time=620)
    assert stretches(blue, day=0, first=1) == [(620, 690)]
    assert stretches(blue, day=1) == [(1920, 2520)]
    assert blue.error("free", room="blue", day=-1) == "bad_value"


def test_find_takes_earliest_then_room_order(client):
    client.room("small", 2)
    client.room("big", 9)
    client.room("mid", 5)
    client.book(0, 60, room="big")
    assert client("find", people=1, minutes=30) == {
        "ok": True,
        "room": "mid",
        "start": 0,
    }
    assert client("find", people=6, minutes=30)["start"] == 60
    assert client.error("find", people=10, minutes=30) == "nothing_free"


def test_plan_sorts_by_start_then_room_order(client):
    client.room("small", 2)
    client.room("big", 9)
    client.book(room="small")
    client.book(room="big")
    client.book(100, 200, room="big")
    listed = client("plan", day=0)["bookings"]
    assert [b["booking"] for b in listed] == [3, 2, 1]
    assert listed[0] == {
        "booking": 3,
        "room": "big",
        "start": 100,
        "end": 200,
        "person": "ann",
        "people": 1,
        "confirmed": False,
    }


def test_usage_counts_joined_bookings_for_parts(client):
    client.room("a")
    client.room("b")
    client("join", room="ab", parts=["a", "b"])
    client.book(room="ab")
    client.book(700, 730, room="a")
    assert client("usage")["rooms"] == [
        {"room": "ab", "minutes": 60},
        {"room": "a", "minutes": 90},
        {"room": "b", "minutes": 60},
    ]
    assert client("usage", week=1, first=1)["rooms"] == [{"room": "ab", "minutes": 0}]
