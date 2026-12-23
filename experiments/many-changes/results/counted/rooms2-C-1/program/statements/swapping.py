from kit import statement

ADD = {"do": "add_room", "room": "blue", "seats": 8}
RED = {"do": "add_room", "room": "red", "seats": 2}
LIST = {"do": "bookings", "room": "blue"}


def book(start, end, person="ann", room="blue", **more):
    return {"do": "book", "room": room, "start": start, "end": end, "person": person, **more}


def swap(first, second):
    return {"do": "swap", "first": first, "second": second}


swapping = statement("swap", (
    "`swap` with `first` and `second`, the numbers of two bookings, lets them exchange their places: each gets the room, "
    "`start` and `end` the other had (so also its length). Each keeps its number, `person`, `people` and series, and no number "
    "is used up. It answers with `minutes` (see `minutes_of_placed_persons`). Both count as moved (see "
    "`messages_about_bookings`). `first` here is a booking number, not the `first` of lists. When both are the same JSON "
    "integer it is `bad_value`, also when no booking has that number; otherwise a value that is not the number of an existing "
    "booking, or not a JSON integer, is `unknown_booking`. All rules of `book` hold for both new places (`too_small`, "
    "`outside_hours`, `blocked`, `over_quota`, `taken`), judged as things would be after the swap: the old places of the two "
    "are no obstacle, but the two new places count for each other (gap and quota). When one is refused, neither booking "
    "changes and no message is sent; when several errors apply to either place, the first in `error_order` is answered."))


@swapping.case()
def rooms_and_times_are_exchanged_and_the_rest_is_kept(run):
    series = {**book(0, 60), "do": "book_series", "every": 1, "times": 1, "people": 2}
    got = run([ADD, RED, series, book(100, 130, "bo", "red"), swap(1, 2), LIST, {**LIST, "room": "red"}, book(500, 510),
               {"do": "cancel_series", "series": 1}, LIST])
    assert got[4] == {"ok": True, "minutes": 90}
    assert got[5]["bookings"] == [{"booking": 2, "start": 0, "end": 60, "person": "bo", "people": 1}]
    assert got[6]["bookings"] == [{"booking": 1, "start": 100, "end": 130, "person": "ann", "people": 2}]
    assert [got[7]["booking"], got[8]["cancelled"], len(got[9]["bookings"])] == [3, 1, 2]


@swapping.case()
def the_same_number_twice_is_bad_and_others_must_exist(run):
    pairs = [(1, 1), (9, 9), (1, 9), (9, 1), (1, True), (1.0, 2), ("1", "2"), ([1], 2), (None, None), (1, 3)]
    got = run([ADD, book(0, 10), book(20, 30), book(40, 50), {"do": "cancel", "booking": 3}, *[swap(*p) for p in pairs]])
    assert [a["error"] for a in got[5:]] == ["bad_value"] * 2 + ["unknown_booking"] * 8


@swapping.case()
def the_old_places_of_the_two_are_no_obstacle(run):
    gap = {"do": "set_gap", "room": "blue", "minutes": 10}
    got = run([ADD, gap, book(0, 60), book(70, 80, "bo"), swap(1, 2), LIST])
    assert got[4] == {"ok": True, "minutes": 70}
    assert [(b["booking"], b["start"], b["end"]) for b in got[5]["bookings"]] == [(2, 0, 60), (1, 70, 80)]
