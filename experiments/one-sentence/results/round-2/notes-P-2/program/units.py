"""Units that belong together: g with kg, and ml with l."""

# How many of the small unit make one of the large unit.
PER_LARGE_UNIT = 1000
# Each small unit with the large unit of its kind.
LARGE_UNITS = {"g": "kg", "ml": "l"}
SMALL_UNITS = {large: small for small, large in LARGE_UNITS.items()}


def in_small_unit(amount, unit):
    """Return the amount and unit, a large unit turned into its small one.

    Any other unit, and None, stays as it is.
    """
    if unit in SMALL_UNITS:
        return amount * PER_LARGE_UNIT, SMALL_UNITS[unit]
    return amount, unit


def in_fitting_unit(amount, unit):
    """Return an amount that is not in a large unit, in the unit to print it.

    From one large unit up, an amount in a small unit is given in the large one.
    """
    if unit in LARGE_UNITS and amount >= PER_LARGE_UNIT:
        return amount / PER_LARGE_UNIT, LARGE_UNITS[unit]
    return amount, unit
