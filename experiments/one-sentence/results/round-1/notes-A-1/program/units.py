"""Units that belong together: their amounts are added up in one sum.

A sum is counted in the small unit, and printed in the large one once there
is enough of it for one. All other units stand for themselves.
"""

# Each small unit with its large one.
_LARGE_UNITS = {"g": "kg", "ml": "l"}
_SMALL_UNITS = {large: small for small, large in _LARGE_UNITS.items()}
_SMALL_PER_LARGE = 1000


def to_summing_unit(amount, unit):
    """Return the amount and the unit in which it is added up."""
    if unit in _SMALL_UNITS:
        return amount * _SMALL_PER_LARGE, _SMALL_UNITS[unit]
    return amount, unit


def to_printed_unit(amount, unit):
    """Return a sum and its unit as they are printed."""
    if unit in _LARGE_UNITS and amount >= _SMALL_PER_LARGE:
        return amount / _SMALL_PER_LARGE, _LARGE_UNITS[unit]
    return amount, unit
