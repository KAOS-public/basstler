"""Units: which of them belong together and can be added up.

A large unit is SMALL_PER_LARGE times its small unit. All other units stand for
themselves.
"""

from fractions import Fraction

SMALL_PER_LARGE = 1000
_SMALL_OF_LARGE = {"kg": "g", "l": "ml"}
_LARGE_OF_SMALL = {small: large for large, small in _SMALL_OF_LARGE.items()}


def to_small_unit(amount, unit):
    """Return the amount and unit, with a large unit turned into its small one."""
    if unit in _SMALL_OF_LARGE:
        return amount * SMALL_PER_LARGE, _SMALL_OF_LARGE[unit]
    return amount, unit


def to_fitting_unit(amount, unit):
    """Return a sum in the unit to print it in.

    The unit must be one that to_small_unit returns. From SMALL_PER_LARGE of a
    small unit up, the large unit is taken.
    """
    if unit in _LARGE_OF_SMALL and amount >= SMALL_PER_LARGE:
        return Fraction(amount, SMALL_PER_LARGE), _LARGE_OF_SMALL[unit]
    return amount, unit
