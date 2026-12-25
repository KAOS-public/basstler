"""A number for each name, such as an item's price, kept in memory."""
from name_values import NameValues


class NameNumbers(NameValues):
    """Numbers by name. A name without one has 0."""

    missing = 0
