"""Everything the program keeps in memory, and the only ways to change bookings."""
from dataclasses import replace
from itertools import count

from roombook.errors import Refused
from roombook.timeline import DAY


def _found(mapping, key, code):
    if key not in mapping:
        raise Refused(code)
    return mapping[key]


class State:
    def __init__(self):
        self.rooms = {}  # name -> Room
        self.bookings = {}  # number -> Booking
        self.waiting = {}  # number -> Waiting, in the order of the numbers
        self.blocks = {}  # number -> Block
        self.quotas = {}  # person -> minutes per week
        self.messages = []  # all messages, in the order in which they were sent
        self.hours = (0, DAY)
        self.now = 0
        self.confirm_within = None
        self.booking_numbers = count(1)
        self.series_numbers = count(1)
        self.waiting_numbers = count(1)
        self.block_numbers = count(1)

    # Looking things up

    def room(self, name):
        return _found(self.rooms, name, "unknown_room")

    def booking(self, number):
        return _found(self.bookings, number, "unknown_booking")

    def waiting_request(self, number):
        return _found(self.waiting, number, "unknown_waiting")

    def block(self, number):
        return _found(self.blocks, number, "unknown_block")

    def sorted_rooms(self):
        """All rooms in the order that every list of rooms has."""
        return sorted(self.rooms.values(), key=lambda room: (room.seats, room.name))

    def in_the_way(self, name, other_name):
        return bool(self.rooms[name].footprint & self.rooms[other_name].footprint)

    def has_started(self, booking):
        return booking.start < self.now

    # Changing bookings; every change that a person hears about goes through here

    def add_booking(self, proposed):
        booking = replace(proposed, number=next(self.booking_numbers))
        self.bookings[booking.number] = booking
        self._send("booked", booking)
        return booking

    def move_bookings(self, moved):
        for booking in sorted(moved, key=lambda booking: booking.number):
            stays = booking.place == self.bookings[booking.number].place
            booking = replace(booking, confirmed=booking.confirmed and stays)
            self.bookings[booking.number] = booking
            self._send("moved", booking)

    def cancel_bookings(self, bookings):
        for booking in sorted(bookings, key=lambda booking: booking.number):
            del self.bookings[booking.number]
            self._send("cancelled", booking)

    def _send(self, kind, booking):
        self.messages.append({
            "person": booking.person,
            "kind": kind,
            "booking": booking.number,
            "room": booking.room,
            "start": booking.start,
            "end": booking.end,
        })
