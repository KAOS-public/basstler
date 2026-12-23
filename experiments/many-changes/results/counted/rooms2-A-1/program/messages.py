"""The messages sent to the persons about their bookings."""


class Mailbox:
    """Collects the changes of a command and sends their messages at its end."""

    def __init__(self):
        self._changes = {}  # booking number -> (kind, booking), not sent yet
        # A list of (person, message), as a person may not hash.
        self._sent = []

    def note(self, kind, booking):
        """Remember what the running command did to the booking."""
        self._changes[booking.number] = kind, booking

    def discard(self):
        """Forget what the running command did, as it has been undone."""
        self._changes.clear()

    def deliver(self):
        """Send one message per changed booking, in the order of the numbers."""
        for number, (kind, booking) in sorted(self._changes.items()):
            message = {"kind": kind, "booking": number, "room": booking.room,
                       "start": booking.start, "end": booking.end}
            self._sent.append((booking.person, message))
        self._changes.clear()

    def rename_person(self, person, name):
        """Hand the messages sent to that person over to the new name.

        The messages of all persons are kept in one list, so those of two who
        become one stay in the order in which they were sent.
        """
        self._sent = [(name if receiver == person else receiver, message)
                      for receiver, message in self._sent]

    def sent_to(self, person):
        """The messages sent to that person, oldest first."""
        return [message for receiver, message in self._sent
                if receiver == person]
