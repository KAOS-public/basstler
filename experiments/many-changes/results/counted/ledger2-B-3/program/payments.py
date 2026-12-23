"""The planned payments still to come."""

from errors import Refused


class Payments:
    def __init__(self):
        self._planned = {}  # number -> from, to, amount, day; oldest first
        self._last_number = 0

    def add(self, source, target, amount, day):
        self._last_number += 1
        self._planned[self._last_number] = {
            "from": source, "to": target, "amount": amount, "day": day}
        return self._last_number

    def get(self, number):
        """A payment still to come."""
        # type(): true and 1.0 would otherwise find payment 1.
        if type(number) is not int or number not in self._planned:
            raise Refused("unknown_payment")
        return self._planned[number]

    def cancel(self, number):
        self.get(number)
        del self._planned[number]

    def pending(self):
        """All payments still to come, highest number first."""
        return [{"payment": number, **payment}
                for number, payment in reversed(self._planned.items())]

    def take_due(self, day):
        """Remove and return the payments of `day`, lowest number first."""
        due = [(number, payment)
               for number, payment in self._planned.items()
               if payment["day"] == day]
        for number, _ in due:
            del self._planned[number]
        return due

    def rename(self, old, new):
        """Let every payment from or to `old` name `new` instead."""
        for payment in self._planned.values():
            for side in ("from", "to"):
                if payment[side] == old:
                    payment[side] = new

    def drop_account(self, name):
        """Forget every payment from or to this account."""
        self._planned = {
            number: payment for number, payment in self._planned.items()
            if name not in (payment["from"], payment["to"])}
