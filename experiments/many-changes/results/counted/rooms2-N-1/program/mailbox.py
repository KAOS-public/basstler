"""The messages sent to persons about their bookings, kept in memory."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Message:
    kind: str
    # The booking as it is afterwards; a cancelled one as it was last.
    booking: object


class Mailbox:
    def __init__(self):
        self._sent = []
        # What the running command did, by booking number.
        self._noted = {}

    def note(self, kind, booking):
        """Keeps a message about the booking until `send`."""
        self._noted[booking.number] = Message(kind, booking)

    def discard(self):
        """Forgets the noted messages: what they tell of was undone."""
        self._noted.clear()

    def send(self):
        """Sends the noted messages in the order of the booking numbers."""
        self._sent += [self._noted[number] for number in sorted(self._noted)]
        self._noted.clear()

    def rename_person(self, old, new):
        """Makes the messages sent to `old` messages to `new`.

        They keep their places in the order of sending.
        """
        self._sent = [
            replace(m, booking=m.booking.renamed(old, new))
            for m in self._sent
        ]

    def sent_to(self, person):
        """The messages to this person, oldest first."""
        return [m for m in self._sent if m.booking.person == person]
