"""The messages about changed bookings, kept in memory."""


class Outbox:
    def __init__(self):
        self._sent = []  # (person, message), oldest first
        self._waiting = {}  # booking number -> (kind, booking)

    def note(self, kind, booking):
        """Remembers what the running command did to a booking.

        Of several notes on one booking, only the last one is sent.
        """
        self._waiting[booking.number] = kind, booking

    def send(self):
        """Sends the noted messages in the order of the booking numbers."""
        for number in sorted(self._waiting):
            kind, booking = self._waiting.pop(number)
            message = {"kind": kind, "booking": number, "room": booking.room,
                       "start": booking.start, "end": booking.end}
            self._sent.append((booking.person, message))

    def rename(self, person, name):
        """Hands the sent messages of `person` over to `name`."""
        self._sent = [(name if to == person else to, message)
                      for to, message in self._sent]

    def sent_to(self, person):
        # Compared one by one: a `person` need not be hashable.
        return [message for to, message in self._sent if to == person]
