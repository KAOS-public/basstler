from helpers import OK, book, lines, refused


def test_one_night_has_no_surcharge(hotel):
    book(hotel)
    assert hotel("bill", booking=1) == {
        "ok": True, "booking": 1, "guest": "Ann", "total": 5000, "paid": 0, "due": 5000,
        "lines": [{"text": "nights", "amount": 5000}]}


def test_each_night_has_its_season(hotel):
    assert hotel("set_season", name="Summer", from_="2027-07-01", to="2027-07-31",
                 percent=20) == OK
    book(hotel, "2027-06-29", "2027-07-03")
    assert lines(hotel) == [("nights", 22000)]


def test_season_rounding_and_rules(ask):
    ask("add_room", room="r1", beds=1, price=4995)
    season = {"from_": "2027-03-01", "to": "2027-03-31", "percent": -50}
    ask("set_season", name="Low", **season)
    assert ask("set_season", name="other", **season) == refused("season overlap")
    assert ask("set_season", name="LOW", **season) == OK
    assert ask("list_seasons")["seasons"][0]["name"] == "Low"
    book(ask, "2027-03-01", "2027-03-04")
    assert lines(ask) == [("nights", 7494)]


def test_long_stay_extra_bed_and_extras(ask):
    ask("add_room", room="r1", beds=1, price=4995)
    ask("set_extra", name="Breakfast", price=800)
    book(ask, "2027-03-01", "2027-03-08", extra_bed=True)
    ask("add_extra", booking=1, name="breakfast", count=3)
    ask("set_extra", name="BREAKFAST", price=1)
    assert lines(ask) == [("nights", 34965), ("extra bed", 10500), ("long stay", -3497),
                          ("3 x Breakfast", 2400)]


def test_payments_and_frozen_bill(hotel):
    book(hotel)
    assert hotel("pay", booking=1, amount=5001) == refused("too much")
    assert hotel("pay", booking=1, amount=5000) == {"ok": True, "due": 0}
    assert hotel("refund", booking=1) == refused("nothing to refund")
    hotel("check_in", booking=1)
    hotel("check_out", booking=1)
    hotel("set_season", name="s", from_="2027-03-01", to="2027-03-01", percent=100)
    assert lines(hotel) == [("nights", 5000)]


def test_late_cancelling(hotel):
    book(hotel, "2027-03-10", "2027-03-18")
    book(hotel, "2027-04-10", "2027-04-11")
    hotel("pay", booking=1, amount=30000)
    assert hotel("cancel", booking=1, on="2027-03-04")["fee"] == 20000
    assert hotel("cancel", booking=2, on="2027-04-03")["fee"] == 0
    assert lines(hotel) == [("cancellation", 20000)]
    assert lines(hotel, 2) == []
    assert hotel("refund", booking=1) == {"ok": True, "refunded": 10000}
