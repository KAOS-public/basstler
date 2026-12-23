"""Transfers planned for a later day."""

from typing import NamedTuple

from numbered import Numbered


class Payment(NamedTuple):
    number: int
    source: str
    target: str
    amount: int
    day: int


class Payments(Numbered):
    """The payments still to come."""

    def add(self, source, target, amount, day):
        """Plan a payment and return its number."""
        return self._start(Payment, source, target, amount, day)

    def rename(self, account, new_name):
        """Use the new name of the account in all payments from or to it."""
        renamed = {account: new_name}
        self._change_each(
            lambda payment: payment._replace(
                source=renamed.get(payment.source, payment.source),
                target=renamed.get(payment.target, payment.target),
            )
        )

    def due(self, day):
        """The payments of this day, in the order of their numbers."""
        return [
            payment for payment in reversed(self.newest_first()) if payment.day == day
        ]

    def drop(self, account):
        """End all payments from or to the account."""
        for payment in self.newest_first():
            if account in (payment.source, payment.target):
                self.end(payment)
