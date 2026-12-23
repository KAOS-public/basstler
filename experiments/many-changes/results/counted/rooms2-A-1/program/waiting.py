"""The requests waiting for their room to become free."""

from dataclasses import asdict, dataclass, replace

from errors import Refused
from numbered import NumberedList


@dataclass(frozen=True)
class Request:
    room: str
    start: int
    end: int
    person: str
    people: int

    def renamed(self, person, name):
        """This one, under the new name if it is of that person."""
        return replace(self, person=name) if self.person == person else self


class WaitingList(NumberedList):
    def __init__(self):
        super().__init__(Request, "unknown_waiting")

    def rename_person(self, person, name):
        for number, request in self.items():
            self._entries[number] = request.renamed(person, name)

    def remove_starting_before(self, time):
        """Remove the requests that would start before that time."""
        for number, request in self.items():
            if request.start < time:
                self.remove(number)

    def book_possible(self, book):
        """Try each request once; the ones that `book` takes stop waiting."""
        for number, request in self.items():
            try:
                book(**asdict(request))
            except Refused:
                continue
            self.remove(number)
