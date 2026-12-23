"""The messages sent to the persons of bookings."""
from collections import defaultdict


class Messages:
    def __init__(self):
        self._sent = defaultdict(list)

    def send(self, kind, room, booking):
        """Tells the booking's person what happened to it, and where it is."""
        self._sent[booking.person].append(
            {"kind": kind, "booking": booking.booking, "room": room,
             "start": booking.start, "end": booking.end})

    def to(self, person):
        """What was sent to the person, oldest first."""
        return list(self._sent.get(person, []))
