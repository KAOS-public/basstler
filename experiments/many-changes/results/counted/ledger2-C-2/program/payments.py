"""The transfers planned for a later day."""

from refusal import Refused


class Payments:
    """The payments still to come, numbered 1, 2, 3, ... over all accounts."""

    def __init__(self):
        self._planned = {}
        self._last_number = 0

    def add(self, source, target, amount, day):
        self._last_number += 1
        self._planned[self._last_number] = {"from": source, "to": target, "amount": amount, "day": day}
        return self._last_number

    def find(self, number):
        """A payment still to come. The type is compared exactly because `True` and `1.0` equal 1."""
        if type(number) is not int or number not in self._planned:
            raise Refused("unknown_payment")
        return self._planned[number]

    def end(self, number):
        del self._planned[number]

    def payers_to(self, name):
        """The accounts that have payments to the account still to come."""
        return {payment["from"] for payment in self._planned.values() if payment["to"] == name}

    def end_all_of(self, name):
        """End every payment from or to the account."""
        self._planned = {number: payment for number, payment in self._planned.items()
                         if name not in (payment["from"], payment["to"])}

    def rename(self, name, new):
        """Make every payment from or to the account use its new name."""
        for payment in self._planned.values():
            for side in ("from", "to"):
                if payment[side] == name:
                    payment[side] = new

    def take_due(self, day):
        """Remove the payments of the day and return them with their numbers, the lowest number first."""
        due = [(number, payment) for number, payment in self._planned.items() if payment["day"] == day]
        for number, _ in due:
            del self._planned[number]
        return due

    def to_come(self):
        """All payments still to come, the highest number first."""
        return [{"payment": number, **payment} for number, payment in reversed(self._planned.items())]
