"""The transfers that are planned for a later day."""

from errors import Refused


class Payments:
    """Keeps the payments still to come and numbers them in one common count."""

    def __init__(self):
        # number -> {"from": ..., "to": ..., "amount": ..., "day": ...}
        self._planned = {}
        self._last_number = 0

    def add(self, source, target, amount, day):
        """Plan a transfer for the day; return the number of the payment."""
        self._last_number += 1
        self._planned[self._last_number] = {
            "from": source,
            "to": target,
            "amount": amount,
            "day": day,
        }
        return self._last_number

    def get(self, number):
        """Return a payment that is still to come."""
        # type() as well: true and 1.0 would otherwise be found as the number 1.
        if type(number) is not int or number not in self._planned:
            raise Refused("unknown_payment")
        return self._planned[number]

    def cancel(self, number):
        self.get(number)  # refuses an unknown payment
        del self._planned[number]

    def payers_to(self, name):
        """Return the accounts that have a payment planned to this one."""
        return {entry["from"] for entry in self._planned.values() if entry["to"] == name}

    def rename(self, old, new):
        """Let every payment from or to the account use its new name."""
        for payment in self._planned.values():
            for side in ("from", "to"):
                if payment[side] == old:
                    payment[side] = new

    def drop_account(self, name):
        """Drop every payment from or to the account."""
        self._planned = {
            number: payment
            for number, payment in self._planned.items()
            if name not in (payment["from"], payment["to"])
        }

    def take_due(self, day):
        """Remove the payments of the day; return them, lowest number first."""
        due = [entry for entry in self._planned.items() if entry[1]["day"] == day]
        for number, _ in due:
            del self._planned[number]
        return due

    def entries(self):
        """Return the payments still to come, highest number first."""
        return [
            {"payment": number, **payment}
            for number, payment in reversed(self._planned.items())
        ]
