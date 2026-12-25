"""What calculations do with texts: put them together, change and count them.

A number is taken as the text that a result shows for it. As in all other
calculations, a missing value makes the result missing.
"""

from fractions import Fraction

from display import shown
from values import MISSING, number_key, text_key


def joined(left, right):
    """Returns the key of the text of both values, one behind the other."""
    if MISSING in (left, right):
        return MISSING
    return text_key(shown(left) + shown(right))


def uppercased(key):
    # A missing value is shown as no characters, which is missing again.
    return text_key(shown(key).upper())


def lowercased(key):
    return text_key(shown(key).lower())


def length(key):
    """Returns the key of the number of characters."""
    if key is MISSING:
        return MISSING
    return number_key(Fraction(len(shown(key))))
