"""The transfers planned for a later day.

A payment is still to come until its day comes or it is ended. This module only
keeps them; Accounts judges them and carries them out.
"""

from dataclasses import dataclass, replace

from numbered import Numbered


@dataclass(frozen=True)
class Payment:
    source: str
    target: str
    amount: int
    day: int

    def renamed(self, old, new):
        """Return the payment with the new name wherever it has the old one."""
        source = new if self.source == old else self.source
        target = new if self.target == old else self.target
        return replace(self, source=source, target=target)


class Payments(Numbered):
    unknown = "unknown_payment"

    def take_due(self, day):
        """End the payments of this day and return them, oldest first."""
        due = [
            (number, payment)
            for number, payment in reversed(self.newest_first())
            if payment.day == day
        ]
        for number, _ in due:
            self.end(number)
        return due

    def rename(self, old, new):
        self.change_each(lambda payment: payment.renamed(old, new))

    def sources_to(self, account):
        """Return the accounts that have planned a payment to the account."""
        return [
            payment.source
            for _, payment in self.newest_first()
            if payment.target == account
        ]

    def end_all_with(self, account):
        """End every payment from or to the account."""
        for number, payment in self.newest_first():
            if account in (payment.source, payment.target):
                self.end(number)
