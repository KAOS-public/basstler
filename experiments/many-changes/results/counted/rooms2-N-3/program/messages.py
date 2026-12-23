"""The messages that tell persons what became of their bookings."""

from typing import NamedTuple


class Message(NamedTuple):
    kind: str
    """`booked`, `moved` or `cancelled`."""
    booking: int
    room: str
    start: int
    end: int


class Outbox:
    """Gathers the changes of one command and then sends them as messages."""

    def __init__(self):
        self._pending = {}  # booking number -> (person, Message)
        self._sent = []  # (person, Message), oldest first

    def note(self, kind, booking):
        """Remember what a command did to a booking, given as it is afterwards.

        A cancelled booking is given as it was last.
        """
        message = Message(
            kind, booking.number, booking.room, booking.start, booking.end
        )
        self._pending[booking.number] = (booking.person, message)

    def send(self):
        """Send what was noted, in the order of the booking numbers."""
        for number in sorted(self._pending):
            person, message = self._pending[number]
            self._sent.append((person, message))
        self._pending.clear()

    def sent_to(self, person):
        return [message for name, message in self._sent if name == person]

    def rename_person(self, old, new):
        """Make what was sent to `old` count as sent to `new`."""
        self._sent = [
            (new if name == old else name, message)
            for name, message in self._sent
        ]
