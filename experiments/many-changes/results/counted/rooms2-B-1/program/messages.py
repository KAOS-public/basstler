"""The messages sent to persons about their bookings, kept in memory."""
from typing import NamedTuple


class Change(NamedTuple):
    """What a command did to one booking."""
    kind: str  # "booked", "moved" or "cancelled"
    room: str  # the room afterwards, for "cancelled" the last one
    booking: object  # the Booking, with its time afterwards or its last one


class Mailbox:
    def __init__(self):
        self._sent = []  # (person, message) of all persons, oldest first

    def send(self, *changes):
        """Send each changed booking's person one message.

        A command calls this once, with all the bookings it changed, so that
        the messages go out in the order of the booking numbers.
        """
        for change in sorted(changes, key=lambda change: change.booking.booking):
            self._send_one(change)

    def sent_to(self, person):
        return [message for owner, message in self._sent if owner == person]

    def rename_person(self, old, new):
        """Hand the messages of the old name over to the new one."""
        self._sent = [(new if owner == old else owner, message)
                      for owner, message in self._sent]

    def _send_one(self, change):
        booking = change.booking
        # A copy of the values: the booking may change later, a message never.
        message = {"kind": change.kind, "booking": booking.booking,
                   "room": change.room, "start": booking.start,
                   "end": booking.end}
        self._sent.append((booking.person, message))
