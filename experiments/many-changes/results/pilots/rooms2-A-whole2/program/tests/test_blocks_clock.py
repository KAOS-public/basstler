def test_block_cancels_overlaps_and_lists_highest_first(blue):
    blue.book()
    blue.book(700, 760)
    assert blue("block", room="blue", start=590, end=700) == {"ok": True, "block": 1}
    blue("block", room="blue", start=2000, end=5000)
    assert blue.numbers() == [2]
    assert [b["block"] for b in blue("blocks", room="blue")["blocks"]] == [2, 1]
    assert blue("unblock", block=1) == {"ok": True}
    assert blue.error("unblock", block=1) == "unknown_block"


def test_gap_counts_towards_blocks_but_block_cancels_only_overlaps(blue):
    blue("set_gap", room="blue", minutes=30)
    blue.book()
    blue("block", room="blue", start=600, end=700)
    assert blue.numbers() == [1]
    assert blue.book(710, 760)["error"] == "blocked"
    assert blue.book(730, 760)["ok"]


def test_clock_and_past(blue):
    blue.book()
    assert blue("now", time=541) == {"ok": True}
    assert blue.error("now", time=540) == "bad_value"
    for do in ("cancel", "confirm"):
        assert blue.error(do, booking=1) == "past"
    assert blue.error("move", booking=1, room="blue", start=900, end=960) == "past"
    assert blue.error("block", room="blue", start=540, end=900) == "past"
    blue("block", room="blue", start=541, end=900)
    assert blue.numbers() == [1]


def test_unconfirmed_bookings_are_cancelled(blue):
    assert blue("set_confirm", minutes=120) == {"ok": True, "before": None}
    for start in (100, 200, 300, 319, 320):
        blue.book(start, start + 1)
    blue("confirm", booking=3)
    blue("now", time=200)
    assert blue.numbers() == [1, 3, 5]


def test_new_place_needs_new_confirmation(blue):
    blue.book()
    blue("confirm", booking=1)
    blue("move", booking=1, room="blue", start=540, end=600)
    assert blue("plan")["bookings"][0]["confirmed"] is True
    blue("move", booking=1, room="blue", start=600, end=660)
    assert blue("plan")["bookings"][0]["confirmed"] is False
