"""How the names and values of a result are shown."""

from decimal import MAX_EMAX, MAX_PREC, MIN_EMIN, Context, Decimal

from lexis import quoted
from values import MISSING, cell_key, is_number_key

# Numbers may be of any length, so the usual limit of 28 digits must not apply.
_EXACT = Context(prec=MAX_PREC, Emax=MAX_EMAX, Emin=MIN_EMIN)


class ShownName(str):
    """A column name that already has the form in which it is printed."""


def shown(key):
    """Returns the value as it is printed."""
    if key is MISSING:
        return ""
    _, content = key
    return _shown_number(content) if is_number_key(key) else content


def shown_name(name):
    """Returns a header cell as it is printed.

    Only numbers are changed, and no name that is a ShownName.
    """
    if isinstance(name, ShownName):
        return name
    key = cell_key(name)
    return shown(key) if is_number_key(key) else name


def printed_line(texts):
    """Returns a line of a result, made of shown names or values."""
    return ",".join(map(_printed_cell, texts))


def _printed_cell(text):
    """Returns the text, in quotes if it could be misread without them."""
    needs_quotes = "," in text or '"' in text or text != text.strip(" ")
    return quoted(text) if needs_quotes else text


def _shown_number(number):
    """Returns the number rounded to at most 2 decimals, without needless signs."""
    # A number in the middle goes away from zero, also below zero.
    hundredths, rest = divmod(abs(number.numerator) * 100, number.denominator)
    if 2 * rest >= number.denominator:
        hundredths += 1
    if not hundredths:
        return "0"
    sign = "-" if number < 0 else ""
    # Decimal writes integers of any length, which str() refuses to do.
    digits = f"{Decimal(hundredths).scaleb(-2, context=_EXACT):f}"
    # There are always 2 decimals here, so no zero of the whole part is lost.
    return sign + digits.rstrip("0").rstrip(".")
