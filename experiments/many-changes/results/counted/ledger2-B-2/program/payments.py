"""The planned payments: transfers that are still to be carried out on a later day."""

from typing import NamedTuple

from refusal import Refused


class Payment(NamedTuple):
    source: str
    target: str
    cents: int
    day: int


class Payments:
    def __init__(self):
        self._planned = {}
        self._last_number = 0

    def add(self, payment):
        """Plan a payment and return its number."""
        self._last_number += 1
        self._planned[self._last_number] = payment
        return self._last_number

    def get(self, number):
        """Return the planned payment with this number; `number` can be any JSON value."""
        # type() first: true and 1.0 would otherwise find payment 1, and a list cannot be a key.
        if type(number) is not int or number not in self._planned:
            raise Refused("unknown_payment")
        return self._planned[number]

    def cancel(self, number):
        """Drop the planned payment with this number, which must be planned."""
        del self._planned[number]

    def payers_to(self, account):
        """Return the accounts that have a payment planned to this one."""
        return [payment.source for payment in self._planned.values() if payment.target == account]

    def drop_of(self, account):
        """Drop every planned payment from or to the account."""
        self._planned = {
            number: payment
            for number, payment in self._planned.items()
            if account not in (payment.source, payment.target)
        }

    def rename(self, account, name):
        """Put the new name of the account into every planned payment from or to it."""
        new_names = {account: name}
        self._planned = {
            number: payment._replace(
                source=new_names.get(payment.source, payment.source),
                target=new_names.get(payment.target, payment.target),
            )
            for number, payment in self._planned.items()
        }

    def take_due(self, day):
        """Remove the payments of this day and return them by number, lowest first."""
        due = sorted(number for number, payment in self._planned.items() if payment.day == day)
        return [(number, self._planned.pop(number)) for number in due]

    def listed(self):
        """Return every planned payment, highest number first."""
        return [
            {
                "payment": number,
                "from": payment.source,
                "to": payment.target,
                "amount": payment.cents,
                "day": payment.day,
            }
            for number, payment in sorted(self._planned.items(), reverse=True)
        ]
