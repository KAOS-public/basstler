"""The money that is set aside in the accounts."""

from errors import Refused


class Holds:
    """Keeps the holds that have not ended and numbers them in one common count."""

    def __init__(self):
        self._open = {}  # number -> (account name, amount)
        self._last_number = 0

    def add(self, name, amount):
        """Set the amount aside for the account; return the number of the hold."""
        self._last_number += 1
        self._open[self._last_number] = (name, amount)
        return self._last_number

    def get(self, number):
        """Return the account name and the amount of a hold that has not ended."""
        # type() as well: true and 1.0 would otherwise be found as the number 1.
        if type(number) is not int or number not in self._open:
            raise Refused("unknown_hold")
        return self._open[number]

    def end(self, number):
        self.get(number)  # refuses an unknown hold
        del self._open[number]

    def rename(self, old, new):
        for number, (holder, amount) in self._open.items():
            if holder == old:
                self._open[number] = (new, amount)  # keeps the order

    def entries(self, name):
        """Return the account's holds, highest number first."""
        return [
            {"hold": number, "amount": amount}
            for number, (holder, amount) in reversed(self._open.items())
            if holder == name
        ]

    def total(self, name):
        """Return how much is set aside in the account."""
        return sum(entry["amount"] for entry in self.entries(name))
