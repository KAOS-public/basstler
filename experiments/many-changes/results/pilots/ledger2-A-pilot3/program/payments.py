"""Planned payments: the transfers whose day has not come yet."""

from typing import NamedTuple

from numbered import Numbered


class Payment(NamedTuple):
    source: str
    target: str
    amount: int
    day: int

    def renamed(self, old, new):
        """This payment after the account `old` has got the name `new`."""
        return self._replace(
            source=new if self.source == old else self.source,
            target=new if self.target == old else self.target,
        )


class Payments(Numbered):
    unknown = "unknown_payment"

    def add(self, payment):
        """Plans a payment and returns its number."""
        return self._start(payment)

    def rename(self, old, new):
        self._update_each(lambda payment: payment.renamed(old, new))

    def listed(self):
        """All planned payments, highest number first."""
        return [
            {
                "payment": number,
                "from": payment.source,
                "to": payment.target,
                "amount": payment.amount,
                "day": payment.day,
            }
            for number, payment in self._newest_first()
        ]

    def take_due(self, day):
        """Ends the payments of `day`; (number, payment) by rising number."""
        due = [
            (number, payment)
            for number, payment in self._running.items()
            if payment.day == day
        ]
        for number, _ in due:
            self.end(number)
        return due

    def drop_of(self, account):
        """Ends all payments from or to the account."""
        dropped = [
            number
            for number, payment in self._running.items()
            if account in (payment.source, payment.target)
        ]
        for number in dropped:
            self.end(number)
