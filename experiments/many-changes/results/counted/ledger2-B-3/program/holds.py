"""The holds that have not ended: money set aside in an account."""

from errors import Refused


class Holds:
    def __init__(self):
        self._open = {}  # number -> (account, amount), oldest first
        self._last_number = 0  # hold numbers count over all accounts

    def add(self, name, amount):
        self._last_number += 1
        self._open[self._last_number] = (name, amount)
        return self._last_number

    def get(self, number):
        """The account and amount of a hold that has not ended."""
        # type(): true and 1.0 would otherwise find hold 1.
        if type(number) is not int or number not in self._open:
            raise Refused("unknown_hold")
        return self._open[number]

    def end(self, number):
        self.get(number)
        del self._open[number]

    def rename(self, old, new):
        for number, (account, amount) in self._open.items():
            if account == old:
                self._open[number] = (new, amount)

    def of(self, name):
        """The holds of an account, highest number first."""
        return [{"hold": number, "amount": amount}
                for number, (account, amount) in reversed(self._open.items())
                if account == name]

    def total(self, name):
        return sum(hold["amount"] for hold in self.of(name))
