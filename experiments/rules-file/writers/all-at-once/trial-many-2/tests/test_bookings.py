from helpers import OK, book, refused


def test_book_and_show(hotel):
    assert book(hotel) == {"ok": True, "booking": 1}
    assert hotel("show_booking", booking=1) == {
        "ok": True, "booking": 1, "room": "r1", "guest": "Ann", "from": "2027-03-01",
        "to": "2027-03-02", "persons": 1, "extra_bed": False, "price": 5000,
        "status": "booked"}
    assert hotel("show_booking", booking=2) == refused("unknown booking")


def test_book_errors_and_no_gaps(hotel):
    assert book(hotel, room="zz", end="2027-03-01") == refused("unknown room")
    assert book(hotel, end="2027-03-01") == refused("no nights")
    assert book(hotel, persons=3) == refused("too many persons")
    assert book(hotel, persons=3, extra_bed=True)["booking"] == 1
    assert book(hotel, persons=9) == refused("room taken")
    assert book(hotel, room="r2")["booking"] == 2  # same guest, same night
    assert book(hotel, "2027-03-02", "2027-03-03")["booking"] == 3


def test_turned_away(hotel):
    book(hotel)
    book(hotel, guest=" bob ")
    book(hotel, guest="ANN", persons=2)
    hotel("set_guest", guest="BOB")
    entries = hotel("list_turned_away")["turned_away"]
    assert [(e["guest"], e["persons"]) for e in entries] == [("bob", 1), ("Ann", 2)]
    assert hotel("list_turned_away", room="zz")["total"] == 0
    assert hotel("list_guests")["total"] == 2


def test_change_booking(hotel):
    book(hotel)
    assert hotel("change_booking", booking=1, to="2027-03-03")["to"] == "2027-03-03"
    hotel("set_price", room="r1", price=1)
    hotel("set_price", room="r2", price=9000)
    assert hotel("change_booking", booking=1, room="r1")["price"] == 5000
    assert hotel("change_booking", booking=1, room="r2", persons=3)["price"] == 9000
    assert hotel("change_booking", booking=1, room="r1") == refused("too many persons")
    assert hotel("show_booking", booking=1)["room"] == "r2"


def test_cancel_and_list(hotel):
    book(hotel, "2027-04-01", "2027-04-02")
    book(hotel)
    assert hotel("cancel", booking=1) == {"ok": True, "fee": 0}
    assert hotel("cancel", booking=1) == refused("booking cancelled")
    assert hotel("change_booking", booking=1) == refused("booking cancelled")
    assert [b["booking"] for b in hotel("list_bookings")["bookings"]] == [2, 1]
    assert hotel("list_bookings", status="cancelled", guest="ann")["total"] == 1
    assert book(hotel, "2027-04-01", "2027-04-02")["booking"] == 3


def test_status_rules(hotel):
    book(hotel)
    assert hotel("check_out", booking=1) == refused("wrong status")
    assert hotel("check_in", booking=1) == OK
    assert hotel("cancel", booking=1) == refused("wrong status")
    moved = hotel("change_booking", booking=1, from_="2027-02-28", room="zz")
    assert moved == refused("wrong status")
    assert hotel("check_out", booking=1) == refused("not settled")
    hotel("pay", booking=1, amount=5000)
    assert hotel("check_out", booking=1) == OK
    assert hotel("add_extra", booking=1, name="x") == refused("wrong status")
    assert hotel("change_booking", booking=1) == refused("wrong status")
    assert book(hotel) == refused("room taken")
