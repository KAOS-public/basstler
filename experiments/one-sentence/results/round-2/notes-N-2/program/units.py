"""Units that belong together, so that their amounts add up to one sum.

A sum is held in the small unit of its pair. All other units, and None for no
unit, are left as they are.
"""

# Each large unit is this many of its small one.
_FACTOR = 1000
_SMALL_OF = {"kg": "g", "l": "ml"}
_LARGE_OF = {small: large for large, small in _SMALL_OF.items()}


def to_summing_unit(amount, unit):
    """Return the amount and the unit in which it is added up."""
    if unit in _SMALL_OF:
        return amount * _FACTOR, _SMALL_OF[unit]
    return amount, unit


def to_printed_unit(total, unit):
    """Return a sum and its unit as they are printed: the large one from 1 of it."""
    if unit in _LARGE_OF and total >= _FACTOR:
        return total / _FACTOR, _LARGE_OF[unit]
    return total, unit
