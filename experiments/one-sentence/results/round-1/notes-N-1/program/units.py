"""Units that belong together: g and kg, ml and l. All others stand alone.

Such a pair is added up in its small unit and printed in the unit that suits
the size of the sum.
"""

# How many of the small unit make one of the large unit.
_PER_LARGE_UNIT = 1000
_LARGE_UNITS = {"g": "kg", "ml": "l"}
_SMALL_UNITS = {large: small for small, large in _LARGE_UNITS.items()}


def in_small_unit(amount, unit):
    """Return amount and unit, with a large unit turned into its small one."""
    if unit in _SMALL_UNITS:
        return amount * _PER_LARGE_UNIT, _SMALL_UNITS[unit]
    return amount, unit


def in_fitting_unit(amount, unit):
    """Return amount and unit, in the large unit from one of it up.

    The unit is one that in_small_unit returns; the amount is the exact one.
    """
    if unit in _LARGE_UNITS and amount >= _PER_LARGE_UNIT:
        return amount / _PER_LARGE_UNIT, _LARGE_UNITS[unit]
    return amount, unit
