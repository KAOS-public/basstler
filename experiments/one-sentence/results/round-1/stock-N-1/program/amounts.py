"""The rule for every number that says how many or how much."""

LEAST = 1
MOST = 1_000_000


def to_amount(value, least=LEAST, most=MOST):
    """Return the value if it is a whole number within the bounds, else None."""
    # Not isinstance: true is an int to Python, but not an amount.
    if type(value) is not int or not least <= value <= most:
        return None
    return value
