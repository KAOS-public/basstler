"""The transfers planned for a later day, by the number of each payment."""

from typing import NamedTuple

from numbered import Numbered


class Payment(NamedTuple):
    source: str
    target: str
    amount: int
    day: int


class Payments(Numbered):
    """The payments still to come."""

    def end_all_of(self, account):
        """End each payment from or to the account."""
        for number, payment in self.highest_first():
            if account in (payment.source, payment.target):
                self.end(number)

    def rename(self, old, new):
        """Put the name `new` wherever a payment has the account `old`."""
        names = {old: new}
        for number, payment in self.highest_first():
            renamed = payment._replace(
                source=names.get(payment.source, payment.source),
                target=names.get(payment.target, payment.target),
            )
            self.replace(number, renamed)

    def take_due(self, day):
        """End the payments of `day` and return them, lowest number first."""
        due = [
            (number, payment)
            for number, payment in reversed(self.highest_first())
            if payment.day == day
        ]
        for number, _ in due:
            self.end(number)
        return due
