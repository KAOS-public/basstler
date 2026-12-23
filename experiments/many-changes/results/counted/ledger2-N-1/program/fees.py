"""The parts of amounts that rates make: fees of commands, and interest."""

# The commands that can carry a fee.
FEE_KINDS = ("withdraw", "transfer")

# The kind of the history entries that pay and receive a fee.
FEE_ENTRY = "fee"

# Rates are in hundredths of a percent: this many make the whole amount.
WHOLE = 10_000


class Fees:
    def __init__(self):
        self._rates = dict.fromkeys(FEE_KINDS, 0)

    def set_rate(self, kind, rate):
        """Set the rate of a command and return the one valid until then."""
        before = self._rates[kind]
        self._rates[kind] = rate
        return before

    def fee(self, kind, amount):
        """The fee on the amount, rounded up because the holder pays it."""
        # Whole numbers only: floats would lose cents on large amounts.
        return -(-amount * self._rates[kind] // WHOLE)


def interest(balance, rate):
    """The interest on the balance, rounded down because the holder gets it."""
    return balance * rate // WHOLE
