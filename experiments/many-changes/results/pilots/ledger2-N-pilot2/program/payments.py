"""The transfers planned for a later day."""

from typing import NamedTuple

from numbered import Numbered
from renaming import renamed


class Payment(NamedTuple):
    source: str
    target: str
    amount: int
    day: int


class Payments(Numbered):
    """The payments still to come. Whether one succeeds is up to `Bank`."""

    unknown = "unknown_payment"

    def take_due(self, day):
        """Remove the payments of this day; return them by rising number."""
        due = [
            (number, payment)
            for number, payment in self._running.items()
            if payment.day == day
        ]
        for number, _ in due:
            self.end(number)
        return due

    def rename_account(self, old, new):
        self.change_each(
            lambda payment: payment._replace(
                source=renamed(payment.source, old, new),
                target=renamed(payment.target, old, new),
            )
        )

    def drop_account(self, account):
        """End all payments from or to the account."""
        dropped = [
            number
            for number, payment in self._running.items()
            if account in (payment.source, payment.target)
        ]
        for number in dropped:
            self.end(number)

    def listed(self):
        """All payments for an answer, highest number first."""
        return [
            {
                "payment": number,
                "from": payment.source,
                "to": payment.target,
                "amount": payment.amount,
                "day": payment.day,
            }
            for number, payment in self.newest_first()
        ]
