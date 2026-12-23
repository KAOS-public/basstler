"""The money set aside on accounts until it is released or captured."""

from refusal import Refused


class Holds:
    """The holds that have not ended, numbered 1, 2, 3, ... over all accounts."""

    def __init__(self):
        self._open = {}
        self._last_number = 0

    def add(self, name, amount):
        self._last_number += 1
        self._open[self._last_number] = (name, amount)
        return self._last_number

    def find(self, number):
        """The account and amount of a hold. The type is compared exactly because `True` and `1.0` equal 1."""
        if type(number) is not int or number not in self._open:
            raise Refused("unknown_hold")
        return self._open[number]

    def end(self, number):
        del self._open[number]

    def rename(self, name, new):
        self._open = {number: (new if account == name else account, amount)
                      for number, (account, amount) in self._open.items()}

    def of(self, name):
        """The holds of one account, the highest number first."""
        return [{"hold": number, "amount": amount}
                for number, (account, amount) in reversed(self._open.items()) if account == name]

    def total(self, name):
        return sum(hold["amount"] for hold in self.of(name))
