"""The messages that tell persons what happened to their bookings."""


class Messages:
    """A command notes what it does to bookings; `send` then delivers it."""

    def __init__(self):
        self.sent = []  # (person, message) of all persons, oldest first
        self.noted = {}  # booking number -> (person, message)

    def note(self, kind, booking):
        """Note that `booking`, as it is now or was last, was `kind`."""
        message = {"kind": kind, "booking": booking.number,
                   "room": booking.room, "start": booking.start,
                   "end": booking.end}
        self.noted[booking.number] = booking.person, message

    def send(self):
        """Deliver what was noted, in the order of the booking numbers."""
        for number in sorted(self.noted):
            self.sent.append(self.noted[number])
        self.noted.clear()

    def of(self, person):
        return [message for owner, message in self.sent if owner == person]

    def rename(self, old, new):
        """Give the messages of `old` to `new`, keeping the order of all."""
        self.sent = [(new if owner == old else owner, message)
                     for owner, message in self.sent]
