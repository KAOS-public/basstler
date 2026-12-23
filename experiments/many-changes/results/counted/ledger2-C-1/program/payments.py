"""The transfers planned for a later day."""

from numbered import Numbered

SIDES = ("from", "to")  # the fields of a payment that name an account


class Payments(Numbered):
    """The payments still to come; each is a dict with `from`, `to`, `amount` and `day`."""

    def listed(self):
        """Every payment with its number, highest number first."""
        return [{"payment": number, **payment} for number, payment in reversed(self.live.items())]

    def take_due(self, day):
        """End the payments of the day and return them with their numbers, lowest number first."""
        due = [(number, payment) for number, payment in self.live.items() if payment["day"] == day]
        for number, _ in due:
            self.end(number)
        return due

    def rename(self, old, new):
        for payment in self.live.values():
            payment.update({side: new for side in SIDES if payment[side] == old})

    def payers_to(self, account):
        """The paying account of each payment to the account."""
        return [payment["from"] for payment in self.live.values() if payment["to"] == account]

    def drop(self, account):
        """End every payment from or to the account."""
        for number, payment in list(self.live.items()):
            if account in (payment[side] for side in SIDES):
                self.end(number)
