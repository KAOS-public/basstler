"""Changes of several bookings at once, which no command makes yet."""

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from store import Booking, Store  # noqa: E402


def booking(number):
    return Booking(number, "blue", number * 100, number * 100 + 60, "ann", 1)


def test_one_change_of_several_bookings_tells_in_the_order_of_their_numbers():
    store = Store()
    store.change_bookings(placed=[booking(3), booking(1)])
    store.change_bookings(placed=[booking(4), replace(booking(3), room="red")], ended=[1])
    told = [(m["kind"], m["booking"], m["room"]) for m in store.messages_of("ann")]
    assert told == [("booked", 1, "blue"), ("booked", 3, "blue"),
                    ("cancelled", 1, "blue"), ("moved", 3, "red"), ("booked", 4, "blue")]
    assert sorted(store.bookings) == [3, 4]
