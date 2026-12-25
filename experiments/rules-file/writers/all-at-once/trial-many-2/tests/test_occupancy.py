from helpers import OK, book, refused


def close(ask, start, end, room="r1"):
    return ask("close_room", room=room, from_=start, to=end)


def test_closing_and_opening(hotel):
    book(hotel)
    assert close(hotel, "2027-03-01", "2027-03-02") == refused("room taken")
    assert close(hotel, "2027-03-02", "2027-03-05") == OK
    assert close(hotel, "2027-03-04", "2027-03-06") == refused("room closed")
    assert book(hotel, "2027-03-04", "2027-03-05") == refused("room closed")
    moved = hotel("change_booking", booking=1, to="2027-03-03")
    assert moved == refused("room closed")
    assert hotel("list_closures")["total"] == 1
    assert hotel("open_room", room="r1", from_="2027-03-03") == refused("not closed")
    assert hotel("open_room", room="r1", from_="2027-03-02") == OK


def test_free_rooms_and_day_sheet(hotel):
    book(hotel, "2027-03-01", "2027-03-03")
    close(hotel, "2027-03-03", "2027-03-04", room="r2")
    free = hotel("free_rooms", from_="2027-03-02", to="2027-03-03")["rooms"]
    assert [r["room"] for r in free] == ["r2"]
    entry = {"booking": 1, "room": "r1", "guest": "Ann", "persons": 1, "status": "booked"}
    assert hotel("day_sheet", date="2027-03-02") == {
        "ok": True, "arrivals": [], "departures": [], "staying": [entry], "free": 1}
    assert hotel("day_sheet", date="2027-03-03")["departures"] == [entry]
