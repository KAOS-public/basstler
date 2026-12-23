"""Things that are numbered 1, 2, 3, ... and end at some time."""

from errors import Refused


class Numbered:
    # The error for a number that nothing running has.
    unknown: str

    def __init__(self):
        # Number -> thing; the oldest comes first.
        self._running = {}
        self._last_number = 0

    def _start(self, thing):
        """Takes up a thing and returns its number."""
        self._last_number += 1
        self._running[self._last_number] = thing
        return self._last_number

    def find(self, number):
        """The thing of this number, if it has not ended."""
        if number not in self._running:
            raise Refused(self.unknown)
        return self._running[number]

    def end(self, number):
        del self._running[number]

    def _update_each(self, update):
        """Puts `update(thing)` in place of each thing; numbers and order stay."""
        self._running = {
            number: update(thing) for number, thing in self._running.items()
        }

    def _newest_first(self):
        return reversed(self._running.items())
