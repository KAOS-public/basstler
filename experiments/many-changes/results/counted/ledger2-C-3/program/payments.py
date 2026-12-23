"""The planned payments that are still to come: transfers for a later day."""

from typing import NamedTuple

from numbered import Numbered


class Payment(NamedTuple):
    source: str
    target: str
    amount: int
    day: int

    def fields(self):
        """The payment under the names that commands use."""
        return {"from": self.source, "to": self.target, "amount": self.amount}


class Payments(Numbered):
    unknown = "unknown_payment"

    def add(self, source, target, amount, day):
        """The number of the new payment."""
        return self._keep(Payment(source, target, amount, day))

    def due(self, day):
        """The numbers of the payments of this day, lowest first."""
        return [number for number, payment in self._open.items() if payment.day == day]

    def end_all_of(self, account):
        """Ends every payment from or to the account."""
        for number, payment in list(self._open.items()):
            if account in (payment.source, payment.target):
                self.end(number)

    def listed(self):
        """The payments, highest number first."""
        return [{"payment": number, **payment.fields(), "day": payment.day} for number, payment in self._newest_first()]
