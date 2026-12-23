"""Things that are numbered 1, 2, 3, ... as they are made and stay open until they are ended."""

from checks import Refused


class Numbered:
    unknown = ""  # the error for a number that names nothing open

    def __init__(self):
        self._open = {}  # number to thing, oldest first
        self._made = 0  # things ever made, so that no number is used twice

    def _keep(self, thing):
        """The number of the new thing."""
        self._made += 1
        self._open[self._made] = thing
        return self._made

    def find(self, number):
        """The open thing of this number. `type`: neither true nor 1.0 is the number 1."""
        if type(number) is not int or number not in self._open:
            raise Refused(self.unknown)
        return self._open[number]

    def end(self, number):
        del self._open[number]

    def rename(self, old, new):
        """Puts the new name of an account wherever an open thing has the old one. Only names of accounts are text."""
        for number, thing in self._open.items():
            named = {field: new for field, value in thing._asdict().items() if value == old}
            self._open[number] = thing._replace(**named)

    def _newest_first(self):
        return reversed(self._open.items())
