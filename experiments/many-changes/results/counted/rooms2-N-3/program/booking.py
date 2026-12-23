"""What a booking holds, and the list of the requests waiting to become one."""

from typing import NamedTuple

from errors import Refused
from numbered import NumberedList
from spans import Span


class Booking(NamedTuple):
    """A booking, or a waiting request for one."""

    number: int
    """Bookings and waiting requests are each numbered on their own."""
    room: str
    start: int
    end: int
    person: str
    people: int
    series: int | None = None
    """The number of the series it was booked in, if it was."""

    def same_place_and_time(self, other):
        mine = (self.room, self.start, self.end)
        return mine == (other.room, other.start, other.end)

    def span(self):
        return Span(self.start, self.end)


def rename_in(entries, old, new):
    """Give the bookings or requests of the person `old` the name `new`.

    `entries` is a dict by number; it is changed in place and keeps its order.
    """
    for number, entry in entries.items():
        if entry.person == old:
            entries[number] = entry._replace(person=new)


class WaitingList(NumberedList):
    unknown_error = "unknown_waiting"

    def add(self, room, start, end, person, people):
        """Let a booking wait and return the number of the request."""
        request = self._add_numbered(
            Booking, room, start, end, person, people
        )
        return request.number

    def rename_person(self, old, new):
        rename_in(self._entries, old, new)

    def remove_all_starting_before(self, time):
        """End all requests that would start before `time`."""
        for request in list(self._entries.values()):
            if request.start < time:
                self.remove(request.number)

    def try_all(self, book):
        """Try once to book each request, in the order of the numbers.

        `book` is Store.book. A request that it accepts stops waiting; one that
        it refuses keeps waiting.
        """
        for request in list(self._entries.values()):
            try:
                book(
                    request.room,
                    request.start,
                    request.end,
                    request.person,
                    request.people,
                )
            except Refused:
                continue
            self.remove(request.number)
