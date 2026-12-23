"""The fees: a rate for each command that has one, and the fee for an amount."""

FEE_KINDS = ("withdraw", "transfer")  # the commands that cost a fee
WHOLE = 10_000  # rates are in hundredths of a percent


class Fees:
    def __init__(self):
        self._rates = dict.fromkeys(FEE_KINDS, 0)

    def set_rate(self, kind, rate):
        """Sets the rate and returns the one valid until now."""
        before = self._rates[kind]
        self._rates[kind] = rate
        return before

    def fee(self, kind, amount):
        # The holder pays the fee, so it is rounded up to whole cents.
        return -(-amount * self._rates[kind] // WHOLE)


def interest(balance, rate):
    """The interest on a balance, with the rate given like a fee rate."""
    # The holder gets the interest, so it is rounded down to whole cents.
    return balance * rate // WHOLE
