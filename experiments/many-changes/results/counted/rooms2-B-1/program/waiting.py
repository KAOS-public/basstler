"""The waiting requests: bookings to be made once their time is free."""
from dataclasses import dataclass, replace

from numbered import Numbered
from values import Refused


@dataclass(frozen=True)
class Request:
    waiting: int
    room: str
    start: int
    end: int
    person: str
    people: int

    def listed(self):
        """Return the request as the list of its room shows it."""
        return {"waiting": self.waiting, "start": self.start,
                "end": self.end, "person": self.person, "people": self.people}


class WaitingList(Numbered):
    def __init__(self):
        super().__init__("unknown_waiting")

    def rename_person(self, old, new):
        """Give the requests of the old name the new one; numbers stay."""
        for number, request in self.items():
            if request.person == old:
                self._entries[number] = replace(request, person=new)

    def end_before(self, time):
        """End the requests whose start is before the time."""
        for number, request in self.items():
            if request.start < time:
                self.end(number)

    def try_all(self, book):
        """Try every request once, in the order of the numbers.

        `book` makes the booking of a request or raises Refused. A request
        that is booked ends, the others keep waiting.
        """
        for number, request in self.items():
            try:
                book(request)
            except Refused:
                continue
            self.end(number)
