from typing import NamedTuple

from errors import Refused


class Payment(NamedTuple):
    sender: str
    receiver: str
    amount: int
    day: int

    def transfer_fields(self):
        """The fields of the `transfer` command that makes this payment."""
        return {"from": self.sender, "to": self.receiver, "amount": self.amount}

    def with_account_renamed(self, account, new_name):
        """The same payment after the account has got its new name."""
        return self._replace(
            sender=new_name if self.sender == account else self.sender,
            receiver=new_name if self.receiver == account else self.receiver,
        )


class Payments:
    """The planned payments still to come, numbered 1, 2, 3, ..."""

    def __init__(self):
        # In the order of the numbers, as dicts keep the order of insertion.
        self._planned = {}
        self._last_number = 0

    def add(self, payment):
        self._last_number += 1
        self._planned[self._last_number] = payment
        return self._last_number

    def find(self, number):
        # type() first: JSON true and 1.0 must not find payment 1, a list cannot be a key.
        if type(number) is not int or number not in self._planned:
            raise Refused("unknown_payment")
        return self._planned[number]

    def cancel(self, number):
        self.find(number)  # Refuses an unknown or ended payment.
        del self._planned[number]

    def rename_account(self, account, new_name):
        for number, payment in self._planned.items():
            self._planned[number] = payment.with_account_renamed(account, new_name)

    def listing(self):
        """Every payment with its number, sorted by day, then by number."""
        by_day = sorted(self._planned.items(), key=lambda item: (item[1].day, item[0]))
        return [
            {"payment": number, **payment.transfer_fields(), "day": payment.day}
            for number, payment in by_day
        ]

    def take_due(self, day):
        """Removes the payments of the day and returns them in number order."""
        due = [
            (number, payment)
            for number, payment in self._planned.items()
            if payment.day == day
        ]
        for number, _ in due:
            del self._planned[number]
        return due
