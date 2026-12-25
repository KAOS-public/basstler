"""Amounts: the numbers that say how many or how much."""


def clean_amount(value, lowest=1, highest=1_000_000):
    """Return the value if it is a whole number within the bounds, else None."""
    # The exact type keeps out true, which Python counts as an int, and 5.0.
    if type(value) is not int:
        return None
    return value if lowest <= value <= highest else None
