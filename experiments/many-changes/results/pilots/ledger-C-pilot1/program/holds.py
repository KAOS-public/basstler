"""The money that is set aside on accounts."""


class Holds:
    """The holds that have not ended, by their number. It only keeps them; what may be held is the bank's decision."""

    def __init__(self):
        self._open = {}
        self._count = 0

    def add(self, account, amount):
        """Sets the amount aside and returns the number of the new hold."""
        self._count += 1
        self._open[self._count] = (account, amount)
        return self._count

    def find(self, number):
        """The account and amount of a hold, or None when there is none of this number."""
        # type() first: true and 1.0 would find the hold 1, and a list cannot be looked up at all
        return self._open.get(number) if type(number) is int else None

    def end(self, number):
        del self._open[number]

    def held(self, account, ending=None):
        """What is set aside on the account, leaving out the hold numbered `ending`."""
        return sum(amount for number, (holder, amount) in self._open.items() if holder == account and number != ending)
