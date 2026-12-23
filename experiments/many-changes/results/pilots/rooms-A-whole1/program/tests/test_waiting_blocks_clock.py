def test_waiting_becomes_booking_after_the_answer(blue):
    blue.book()
    assert blue.book(wait=True, person="bob") == {"ok": True, "waiting": 1}
    assert blue.ok("waiting", room="blue")["waiting"] == [
        {"waiting": 1, "start": 540, "end": 600, "person": "bob", "people": 1}]
    assert blue.ok("cancel", booking=1) == {}
    assert blue.ok("waiting", room="blue") == {"waiting": []}
    assert blue.ok("messages", person="bob")["messages"][0]["booking"] == 2
    assert blue.error("cancel_waiting", waiting=1) == "unknown_waiting"


def test_wait_does_not_hide_other_errors(blue):
    blue.book()
    assert blue.book(wait=True, people=9)["error"] == "too_small"


def test_block(blue):
    blue.book()
    blue.ok("set_gap", room="blue", minutes=15)
    assert blue.ok("block", room="blue", start=570, end=3000) == {"block": 1}
    assert blue.ok("messages", person="ann")["messages"][-1]["kind"] == "cancelled"
    assert blue.book(wait=True)["error"] == "blocked"
    assert blue.book(510, 570)["ok"]
    blue.ok("unblock", block=1)
    assert blue.error("unblock", block=1) == "unknown_block"


def test_past(blue):
    blue.ok("book_series", room="blue", start=540, end=600, person="ann",
            every=1, times=2)
    blue.ok("now", time=541)
    assert blue.error("now", time=540) == "bad_value"
    assert blue.book(540, 600, people=9)["error"] == "past"
    assert blue.error("cancel", booking=1) == "past"
    assert blue.error("confirm", booking=1) == "past"
    assert blue.error("swap", first=1, second=2) == "past"
    assert blue.error("block", room="blue", start=540, end=600) == "past"
    assert blue.ok("cancel_series", series=1) == {"cancelled": 1}
    assert blue.error("cancel_series", series=1) == "unknown_series"


def test_late_waiting_ends_silently(blue):
    blue.book()
    blue.book(wait=True, person="bob")
    blue.ok("now", time=541)
    assert blue.ok("waiting", room="blue") == {"waiting": []}
    assert blue.ok("messages", person="bob") == {"messages": []}


def test_confirmation(blue):
    blue.book(540, 600)
    blue.book(600, 660)
    blue.book(700, 760)
    blue.ok("set_confirm", minutes=120)
    blue.ok("confirm", booking=2)
    blue.ok("confirm", booking=2)
    blue.ok("now", time=500)
    assert [b["booking"] for b in blue.ok("plan", day=0)["bookings"]] == [2, 3]
    blue.ok("move", booking=2, room="blue", start=600, end=660)
    assert blue.ok("plan", day=0)["bookings"][0]["confirmed"] is True
    blue.ok("move", booking=2, room="blue", start=610, end=660)
    assert blue.ok("plan", day=0)["bookings"][0]["confirmed"] is False
    assert blue.error("set_confirm", minutes=0) == "bad_value"
