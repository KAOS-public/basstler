"""The planned payments: transfers that wait for their day."""

from typing import NamedTuple

from numbered import Numbered


class Payment(NamedTuple):
    source: str
    target: str
    amount: int
    day: int


class Payments(Numbered):
    unknown = "unknown_payment"

    def rename(self, old, new):
        def renamed(name):
            return new if name == old else name

        self.change_all(
            lambda payment: payment._replace(
                source=renamed(payment.source), target=renamed(payment.target)
            )
        )

    def entries(self):
        """All payments still to come, highest number first."""
        return [
            {
                "payment": number,
                "from": payment.source,
                "to": payment.target,
                "amount": payment.amount,
                "day": payment.day,
            }
            for number, payment in self.highest_first()
        ]

    def _end_all(self, matches):
        """Ends the payments that match and returns them, lowest number first."""
        ended = [(n, payment) for n, payment in self._open.items() if matches(payment)]
        for number, _ in ended:
            self.end(number)
        return ended

    def take_due(self, day):
        return self._end_all(lambda payment: payment.day == day)

    def end_with(self, account):
        """Ends the payments that an account pays or receives."""
        self._end_all(lambda payment: account in (payment.source, payment.target))
