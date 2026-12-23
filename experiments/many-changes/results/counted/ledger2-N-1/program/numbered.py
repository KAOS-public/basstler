"""Things with a number that stay until they are ended."""


class Numbered:
    """The things that have not ended. Numbers count 1, 2, 3, ...

    A thing is anything with a `number`, which is its first field.
    """

    def __init__(self):
        self._open = {}
        self._last_number = 0

    def _start(self, make, *fields):
        """Make a thing with the next number and return that number."""
        self._last_number += 1
        self._open[self._last_number] = make(self._last_number, *fields)
        return self._last_number

    def find(self, number):
        """Return the thing with this number, or None if there is none."""
        # type() rather than isinstance(): true and 1.0 must not find number 1.
        return self._open.get(number) if type(number) is int else None

    def end(self, thing):
        del self._open[thing.number]

    def _change_each(self, change):
        """Put `change(thing)` in the place of each thing; numbers stay."""
        self._open = {number: change(thing) for number, thing in self._open.items()}

    def newest_first(self):
        return list(reversed(self._open.values()))
