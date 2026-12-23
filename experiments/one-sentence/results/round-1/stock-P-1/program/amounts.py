"""Amounts: numbers that say how many or how much."""


def to_amount(value, lowest=1, highest=1_000_000):
    """Return the value if it is a whole number within the bounds, else None."""
    # Not isinstance: true and false would pass as the integers 1 and 0.
    if type(value) is not int or not lowest <= value <= highest:
        return None
    return value


def less_percent(cents, percent):
    """Take the percentage off; round to whole cents, half a cent upwards."""
    # Whole numbers only: floats and round() would miss some of the halves.
    return (cents * (100 - percent) + 50) // 100
