"""Tests of the reference program against the texts of the requirements."""

import json
import os
import pathlib
import subprocess
import sys
import unittest

MAIN = pathlib.Path(__file__).with_name("main.py")


def run(step, *requests):
    """The answers to the requests, given to one fresh program."""
    done = subprocess.run(
        [sys.executable, str(MAIN)],
        input="".join(json.dumps(one) + "\n" for one in requests),
        env={**os.environ, "REFERENCE_STEP": str(step)},
        capture_output=True, encoding="utf-8", check=True,
    )
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert len(answers) == len(requests) and not done.stderr
    return answers


def do(action, **fields):
    """A request; ``start`` stands for the field ``from``."""
    if "start" in fields:
        fields["from"] = fields.pop("start")
    return {"action": action, **fields}


def room(code="r1", beds=2, price=5000):
    return do("add_room", room=code, beds=beds, price=price)


def book(code="r1", guest="Ann", start="2027-03-01", to="2027-03-02", **more):
    return do("book", room=code, guest=guest, start=start, to=to, **more)


def bill(number=1):
    return do("bill", booking=number)


def lines(answer):
    return [(one["text"], one["amount"]) for one in answer["lines"]]


def error(text):
    return {"ok": False, "error": text}


OK = {"ok": True}


class Requirements(unittest.TestCase):
    def check(self, step, *pairs):
        """Each pair is a request and its answer; ``None`` is not checked."""
        got = run(step, *(pair[0] for pair in pairs))
        for (request, expected), answer in zip(pairs, got):
            if expected is not None:
                self.assertEqual(answer, expected, request)

    def test_rooms_and_fields(self):
        for step in (1, 2, 24):
            self.check(step,
                ({}, error("unknown action")), (do(["x"]), error("unknown action")),
                (do("add_room", room="R", beds=0), error("bad room")),
                (do("add_room", room="r", beds=True, price=1), error("bad beds")),
                (do("add_room", room="r", beds=2.0, price=1), error("bad beds")),
                (do("add_room", room="r", beds=2, price=None), error("bad price")),
                (do("add_room", room="r\n", beds=2, price=1), error("bad room")),
                (room("b"), OK), (room("a10"), OK), (room("a9"), OK), (room("b", 11), error("bad beds")),
                (room("b"), error("room exists")))
        got = run(1, room("b"), room("a10"), room("a9"), do("list_rooms", limit=0))[-1]
        self.assertEqual([one["room"] for one in got["rooms"]], ["a10", "a9", "b"])
        self.assertEqual(set(got), {"ok", "rooms"})

    def test_names(self):
        self.check(3,
            (do("set_guest", guest="  ann   LEE ", phone=" 5 "), OK), (do("set_guest", guest="Bob"), OK),
            (do("set_guest", guest="Ärn"), OK), (do("set_guest", guest="   "), error("bad guest")),
            (do("set_guest", guest="x" + " " * 60 + "y", phone=""), error("bad phone")),
            (do("set_guest", guest="Zoe"), OK), (do("set_guest", guest="ANN lee", phone="7"), OK),
            (do("list_guests"), {"ok": True, "guests": [{"guest": "ann LEE", "phone": "7"},
                {"guest": "Bob", "phone": None}, {"guest": "Zoe", "phone": None}, {"guest": "Ärn", "phone": None}]}))

    def test_spaces_and_code_points(self):
        for step in range(3, 25):
            got = run(step, do("set_guest", guest=" \tA\t\tb\n ", phone="e\u0301" * 15), do("set_guest", guest="\U0001f600" * 40),
                do("set_guest", guest="e\u0301" * 20 + "x"), do("set_guest", guest="B", phone="e\u0301" * 15 + "x"), do("list_guests"))
            self.assertEqual(got[:4], [OK, OK, error("bad guest"), error("bad phone")])
            self.assertEqual([one["guest"] for one in got[4]["guests"]], ["\tA\t\tb\n", "\U0001f600" * 40])

    def test_minus_zero(self):
        for step in range(1, 25):
            done = subprocess.run([sys.executable, str(MAIN)], capture_output=True, encoding="utf-8", check=True,
                input='{"action": "add_room", "room": "a", "beds": -0, "price": 1}\n{"action": "add_room", "room": "a", "beds": 1, "price": -0}\n{"action": "list_rooms"}\n',
                env={**os.environ, "REFERENCE_STEP": str(step)})
            got = [json.loads(line) for line in done.stdout.splitlines()]
            self.assertEqual(got[:2], [error("bad beds"), OK])
            self.assertEqual(got[2]["rooms"], [{"room": "a", "beds": 1, "price": 0}])
            self.assertNotIn("-0", done.stdout)

    def test_booking_and_dates(self):
        self.check(4, (room(), OK), (room("r2"), OK),
            (book("r9", to="2027-02-30"), error("bad to")), (book("r9", start="2100-01-01"), error("bad from")),
            (book("r9", to="2027-03-01"), error("unknown room")), (book(to="2027-03-01"), error("no nights")),
            (book(), {"ok": True, "booking": 1}), (book(), error("room taken")),
            (book("r2", "ANN"), error("guest busy")), (book(guest="Bob"), error("room taken")),
            (book(guest="ANN", start="2027-03-02", to="2027-03-03"), {"ok": True, "booking": 2}),
            (do("show_booking", booking=2), {"ok": True, "booking": 2, "room": "r1", "guest": "Ann",
                "from": "2027-03-02", "to": "2027-03-03"}),
            (do("show_booking", booking=0), error("bad booking")), (do("show_booking", booking=3), error("unknown booking")))

    def test_cancel_before_and_after(self):
        self.check(9, (room(), OK), (book(), None), (do("cancel", booking=1), OK),
            (do("show_booking", booking=1), error("unknown booking")), (book(), {"ok": True, "booking": 2}))
        self.check(10, (room(), OK), (room("r2"), OK), (book(), None), (do("cancel", booking=1), OK),
            (do("cancel", booking=1), error("booking cancelled")),
            (do("change_booking", booking=1, room="zz"), error("booking cancelled")),
            (bill(), {"ok": True, "booking": 1, "guest": "Ann", "lines": [], "total": 0}),
            (book("r2"), {"ok": True, "booking": 2}), (book(), error("guest busy")),
            (do("list_bookings", status="in"), error("bad status")))
        got = run(10, room(), book(), do("cancel", booking=1), book(guest="Bob"),
                  do("list_bookings"), do("list_bookings", status="cancelled"), do("list_bookings", guest="BOB", room="r1"))
        self.assertEqual([[b["booking"] for b in one["bookings"]] for one in got[4:]], [[1, 2], [1], [2]])

    def test_change_and_no_trace(self):
        self.check(6, (room(), OK), (room("r2"), OK), (book(to="2027-03-05"), None),
            (book("r1", "Bob"), error("room taken")), (do("list_guests"), {"ok": True, "guests": [{"guest": "Ann", "phone": None}]}),
            (book("r2", "bob"), {"ok": True, "booking": 2}),
            (do("change_booking", booking=1, start="2027-03-02", to="2027-03-06"),
                {"ok": True, "booking": 1, "room": "r1", "guest": "Ann", "from": "2027-03-02", "to": "2027-03-06"}),
            (do("change_booking", booking=2, room="r1"), None), (do("change_booking", booking=2, start="2027-03-02"), error("no nights")),
            (do("change_booking", booking=2, to="2027-03-03"), error("room taken")),
            (do("change_booking", booking=9, room="q"), error("unknown booking")),
            (do("change_booking", booking=2, room="q"), error("unknown room")))

    def test_short_stay(self):
        for step, expected in ((7, [("nights", 5000), ("short stay", 1000)]), (13, [("nights", 5000), ("short stay", 1000)]), (14, [("nights", 5000)]), (24, [("nights", 5000)])):
            self.assertEqual(lines(run(step, room(), book(), bill())[-1]), expected)
        self.assertEqual(lines(run(7, room(), book(to="2027-03-03"), bill())[-1]), [("nights", 10000)])

    def test_persons_and_extra_bed(self):
        self.check(15, (room(), OK), (book(persons=3, extra_bed=True), error("too many persons")))
        self.check(24, (room(), OK), (room("r2", 1), OK), (book(persons=3), error("too many persons")),
            (book(persons=4, extra_bed=True), error("too many persons")), (book(persons=21, extra_bed=1), error("bad persons")),
            (book(extra_bed=1), error("bad extra_bed")), (book(persons=3, extra_bed=True), {"ok": True, "booking": 1}),
            (do("change_booking", booking=1, extra_bed=False), error("too many persons")),
            (do("change_booking", booking=1, room="r2"), error("too many persons")),
            (do("change_booking", booking=1, extra_bed=False, persons=2), None),
            (do("free_rooms", start="2027-03-01", to="2027-03-02"), {"ok": True, "rooms": [{"room": "r2", "beds": 1, "price": 5000}]}),
            (do("free_rooms", start="2027-03-02", to="2027-03-03", persons=2), {"ok": True, "rooms": [{"room": "r1", "beds": 2, "price": 5000}]}),
            (do("free_rooms", start="2027-03-02", to="2027-03-02"), error("no nights")))

    def test_seasons(self):
        season = do("set_season", name="High", start="2027-07-01", to="2027-07-31", percent=20)
        stay = book(start="2027-06-29", to="2027-07-03")
        summer = book(start="2027-07-31", to="2027-08-03")
        for step, first, second in ((9, 20000, 18000), (17, 20000, 18000), (18, 22000, 16000), (24, 22000, 16000)):
            got = run(step, room(), stay, season, summer, bill(1), bill(2))
            self.assertEqual([lines(one)[0][1] for one in got[4:]], [first, second])
        half = do("set_season", name="low", start="2027-03-01", to="2027-03-31", percent=-50)
        self.assertEqual(lines(run(9, room(price=4995), half, book(to="2027-03-04"), bill())[-1])[0][1], 7494)
        self.check(24, (season, OK), (do("set_season", name="b", start="2027-07-31", to="2027-08-01", percent=1), error("season overlap")),
            (do("set_season", name="b", start="2027-07-31", to="2027-07-01", percent=-91), error("bad percent")),
            (do("set_season", name="b", start="2027-07-31", to="2027-07-01", percent=1), error("no days")),
            (do("set_season", name="HIGH", start="2027-07-05", to="2027-07-05", percent=5), OK),
            (do("list_seasons"), {"ok": True, "total": 1, "seasons": [{"name": "High", "from": "2027-07-05", "to": "2027-07-05", "percent": 5}]}))

    def test_payments(self):
        self.check(11, (room(), OK), (book(), None), (do("pay", booking=1, amount=2000), {"ok": True, "due": 4000}),
            (do("pay", booking=1, amount=4001), error("too much")), (do("pay", booking=1, amount=1000), {"ok": True, "due": 3000}),
            (do("refund", booking=1), error("nothing to refund")), (do("cancel", booking=1), OK),
            (bill(), {"ok": True, "booking": 1, "guest": "Ann", "lines": [], "total": 0, "paid": 3000, "due": -3000}),
            (do("pay", booking=1, amount=1), error("too much")), (do("refund", booking=1), {"ok": True, "refunded": 3000}),
            (do("refund", booking=1), error("nothing to refund")))

    def test_list_parts(self):
        first, second = ({"room": code, "beds": 2, "price": 5000} for code in ("r1", "r2"))
        self.check(12, (room("r2"), OK), (room(), OK), (room("r3"), OK),
            (do("list_rooms", skip=1, limit=1), {"ok": True, "rooms": [second], "total": 3}),
            (do("list_rooms", limit=1), {"ok": True, "rooms": [first], "total": 3}),
            (do("list_rooms", skip=9), {"ok": True, "rooms": [], "total": 3}),
            (do("list_rooms", skip=-1, limit=0), error("bad skip")), (do("list_rooms", limit=0), error("bad limit")),
            (do("list_bookings", skip=-1, status="x"), error("bad status")))
        self.check(24, (do("list_turned_away", room="", skip=-1), error("bad room")), (do("list_closures", limit=0), error("bad limit")))

    def test_extras(self):
        got = run(24, room(), book(), do("set_extra", name="Breakfast", price=800), do("add_extra", booking=1, name=" breakfast", count=3),
            do("set_extra", name="BREAKFAST", price=900), do("add_extra", booking=1, name="breakfast"), do("change_booking", booking=1, extra_bed=True), bill(),
            do("add_extra", booking=1, name="tea"), do("add_extra", booking=1, name="tea", count=0), do("list_extras"))
        self.assertEqual(lines(got[7]), [("nights", 5000), ("extra bed", 1500), ("3 x Breakfast", 2400), ("1 x Breakfast", 900)])
        self.assertEqual(got[8:], [error("unknown extra"), error("bad count"), {"ok": True, "extras": [{"name": "Breakfast", "price": 900}], "total": 1}])

    def test_check_in_and_out(self):
        self.check(24, (room(), OK), (room("r2"), OK), (book(), None), (do("check_out", booking=1), error("wrong status")),
            (do("check_in", booking=1), OK), (do("check_in", booking=1), error("wrong status")), (do("cancel", booking=1), error("wrong status")),
            (do("change_booking", booking=1, start="2027-02-28", room="q"), error("wrong status")),
            (do("change_booking", booking=1, start="2027-03-01", room="r2", to="2027-03-03"), None),
            (do("check_out", booking=1), error("not settled")), (do("pay", booking=1, amount=10000), {"ok": True, "due": 0}),
            (do("check_out", booking=1), OK), (do("set_season", name="s", start="2027-01-01", to="2027-12-31", percent=50), OK),
            (bill(), {"ok": True, "booking": 1, "guest": "Ann", "lines": [{"text": "nights", "amount": 10000}], "total": 10000, "paid": 10000, "due": 0}),
            (do("add_extra", booking=1, name="x"), error("wrong status")), (do("change_booking", booking=1), error("wrong status")),
            (book("r2"), error("room taken")), (book(), {"ok": True, "booking": 2}), (do("cancel", booking=2), {"ok": True, "fee": 0}),
            (do("check_in", booking=2), error("wrong status")), (do("add_extra", booking=2, name="x"), error("booking cancelled")))

    def test_prices(self):
        got = run(24, room(), room("r2", price=7000), book(), do("set_price", room="r1", price=9000), do("change_booking", booking=1, room="r1", to="2027-03-03"),
            do("change_booking", booking=1, room="r2"), do("change_booking", booking=1, room="r1"), do("set_price", room="q", price=1), bill())
        self.assertEqual([one["price"] for one in got[4:7]], [5000, 7000, 9000])
        self.assertEqual((got[7], got[8]["total"]), (error("unknown room"), 18000))

    def test_closures(self):
        def close(start, to, code="r1"):
            return do("close_room", room=code, start=start, to=to)
        self.check(24, (room(), OK), (book(), None), (close("2027-03-01", "2027-03-05"), error("room taken")), (close("2027-03-02", "2027-03-05"), OK),
            (close("2027-03-04", "2027-03-06"), error("room closed")), (close("2027-03-05", "2027-03-05"), error("no nights")), (close("2027-03-05", "2027-03-05", "q"), error("unknown room")),
            (book(start="2027-03-04", to="2027-03-06", persons=3), error("too many persons")), (book(start="2027-03-04", to="2027-03-06"), error("room closed")),
            (do("change_booking", booking=1, to="2027-03-03"), error("room closed")), (do("free_rooms", start="2027-03-04", to="2027-03-05"), {"ok": True, "rooms": []}),
            (do("list_closures"), {"ok": True, "total": 1, "closures": [{"room": "r1", "from": "2027-03-02", "to": "2027-03-05"}]}),
            (do("open_room", room="r1", start="2027-03-03"), error("not closed")), (do("open_room", room="r1", start="2027-03-02"), OK), (book(start="2027-03-04", to="2027-03-06"), {"ok": True, "booking": 2}),
            (do("list_turned_away"), {"ok": True, "turned_away": [], "total": 0}))

    def test_long_stay(self):
        def long(step, to, **more):
            return run(step, room(price=4995), book(to=to, **more), do("set_extra", name="tea", price=1), do("add_extra", booking=1, name="tea"), bill())[-1]
        self.assertEqual(lines(long(24, "2027-03-08")), [("nights", 34965), ("long stay", -3497), ("1 x tea", 1)])
        self.assertEqual(lines(long(24, "2027-03-29", extra_bed=True)), [("nights", 139860), ("extra bed", 42000), ("long stay", -34965), ("1 x tea", 1)])
        self.assertEqual(lines(long(24, "2027-03-28"))[1], ("long stay", -13487))
        self.assertEqual(lines(long(24, "2027-03-07")), [("nights", 29970), ("1 x tea", 1)])
        self.assertEqual(lines(long(19, "2027-03-08")), [("nights", 34965), ("1 x tea", 1)])

    def test_guest_busy_withdrawn(self):
        self.assertEqual(run(20, room(), room("r2"), book(), book("r2"))[-1], error("guest busy"))
        self.assertEqual(run(21, room(), room("r2"), book(), book("r2"))[-1], {"ok": True, "booking": 2})

    def test_cancellation_fee(self):
        for day, fee in (("2027-02-22", 0), ("2027-02-23", 17483), ("2027-04-01", 17483), (None, 0)):
            got = run(24, room(price=4995), book(to="2027-03-08"), do("pay", booking=1, amount=20000), do("cancel", booking=1, on=day), bill(), do("refund", booking=1), book())
            self.assertEqual(got[3], {"ok": True, "fee": fee})
            self.assertEqual(lines(got[4]), [("cancellation", fee)] if fee else [])
            self.assertEqual((got[5]["refunded"], got[6]["ok"]), (20000 - fee, True))
        self.assertEqual(run(24, room(), book(), do("cancel", booking=1, on="x"))[-1], error("bad on"))
        self.assertEqual(run(21, room(), book(), do("cancel", booking=1, on="2027-03-01"))[-1], OK)

    def test_turned_away(self):
        entry = {"room": "r1", "guest": "Bob  X", "from": "2027-03-01", "to": "2027-03-02", "persons": 9}
        self.check(24, (room(), OK), (room("r2"), OK), (book(), None), (book(guest=" bob  X", persons=9), error("room taken")), (book(guest="ANN"), error("room taken")),
            (book("r2", "Cy", start="2027-03-02", to="2027-03-03"), {"ok": True, "booking": 2}), (book("r1", "BOB x", start="2027-03-05", to="2027-03-06"), {"ok": True, "booking": 3}),
            (do("change_booking", booking=3, start="2027-03-01"), error("room taken")),
            (do("list_turned_away"), {"ok": True, "total": 2, "turned_away": [{**entry, "guest": "bob X"}, {**entry, "guest": "Ann", "persons": 1}]}),
            (do("list_turned_away", room="r2"), {"ok": True, "total": 0, "turned_away": []}))

    def test_day_sheet(self):
        def entry(number, code, guest, status="booked"):
            return {"booking": number, "room": code, "guest": guest, "persons": 1, "status": status}
        self.check(24, *((room(code), OK) for code in ("r1", "r2", "r3", "r4")), (book("r2", "Ann", "2027-03-02", "2027-03-05"), None), (book("r1", "Bob", "2027-03-01", "2027-03-05"), None),
            (book("r1", "Cy", "2027-03-05", "2027-03-06"), None), (book("r3", "Di", "2027-03-04", "2027-03-07"), None), (book("r4", "Ed", "2027-03-05", "2027-03-07"), None),
            (do("cancel", booking=5), None), (do("check_in", booking=2), OK), (do("close_room", room="r4", start="2027-03-05", to="2027-03-06"), OK),
            (do("day_sheet", date="2027-03-05"), {"ok": True, "arrivals": [entry(3, "r1", "Cy")], "departures": [entry(2, "r1", "Bob", "in"), entry(1, "r2", "Ann")],
                "staying": [entry(4, "r3", "Di")], "free": 1}), (do("day_sheet"), error("bad date")))


if __name__ == "__main__":
    unittest.main()
