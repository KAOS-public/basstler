"""The requests waiting for their time to become free."""
from dataclasses import dataclass
from itertools import count

from booking.errors import Refused


@dataclass(frozen=True)
class Request:
    waiting: int
    room: str
    wanted: object
    """The booking asked for, without a booking number."""

    def listed(self):
        """The fields a list of waiting requests shows."""
        shown = self.wanted.listed()
        del shown["booking"]
        return {"waiting": self.waiting, **shown}


class WaitingList:
    def __init__(self):
        self._requests = []
        self._numbers = count(1)

    def add(self, room, wanted):
        """Stores a new request and returns its number."""
        request = Request(next(self._numbers), room, wanted)
        self._requests.append(request)
        return request.waiting

    def all(self):
        """The requests that have not ended, by number."""
        return list(self._requests)

    def of(self, room):
        return [r for r in self._requests if r.room == room]

    def end(self, request):
        self._requests.remove(request)

    def end_all_of(self, room):
        for request in self.of(room):
            self.end(request)

    def cancel(self, number):
        for request in self._requests:
            if request.waiting == number:
                self.end(request)
                return
        raise Refused("unknown_waiting")
