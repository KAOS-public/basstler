"""The planned payments: transfers that are still to come."""

import itertools
from typing import NamedTuple


class Payment(NamedTuple):
    number: int
    source: str
    target: str
    amount: int
    day: int


class Payments:
    def __init__(self):
        # The payments still to come, by number, oldest first.
        self._payments = {}
        # One count for all accounts together.
        self._numbers = itertools.count(1)

    def add(self, source, target, amount, day):
        """Plan a payment and return its number."""
        number = next(self._numbers)
        self._payments[number] = Payment(number, source, target, amount, day)
        return number

    def find(self, number):
        """Return the payment with this number; None if it is not to come."""
        # Only an int is a number: true and 1.0 would otherwise find payment 1.
        return self._payments.get(number) if type(number) is int else None

    def end(self, number):
        del self._payments[number]

    def rename(self, old, new):
        """Put the new name of an account wherever it pays or receives."""
        names = {old: new}
        for number, payment in self._payments.items():
            # Replacing a value keeps its place in the order of the dict.
            self._payments[number] = payment._replace(
                source=names.get(payment.source, payment.source),
                target=names.get(payment.target, payment.target),
            )

    def end_all_of(self, account):
        """End every payment that an account pays or receives."""
        for payment in self.to_come():
            if account in (payment.source, payment.target):
                self.end(payment.number)

    def take_due(self, day):
        """End the payments of a day and return them, lowest number first."""
        due = [payment for payment in self._payments.values() if payment.day == day]
        for payment in due:
            self.end(payment.number)
        return due

    def to_come(self):
        """Return the payments still to come, highest number first."""
        return list(reversed(self._payments.values()))
