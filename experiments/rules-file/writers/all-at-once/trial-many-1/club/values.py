"""Reading and writing single values: ids, years, amounts, percentages."""
import re

from club.errors import LineError

ID = re.compile(r"[a-z][a-z0-9-]{0,19}")
YEAR = re.compile(r"(?:19|20)[0-9]{2}")
AMOUNT = re.compile(r"([0-9]{1,6})(?:\.([0-9]{2}))?")
PERCENTAGE = re.compile(r"100|[1-9][0-9]?")


def well_formed(pattern, kind, word):
    match = pattern.fullmatch(word)
    if not match:
        raise LineError(f"bad {kind} {word}")
    return match


def read_id(word):
    return well_formed(ID, "id", word).group()


def read_year(word):
    return int(well_formed(YEAR, "year", word).group())


def read_amount(word):
    """An amount of money, as a number of cents."""
    units, cents = well_formed(AMOUNT, "amount", word).groups()
    return int(units) * 100 + int(cents or 0)


def read_percentage(word):
    return int(well_formed(PERCENTAGE, "percentage", word).group())


def format_amount(cents):
    return f"{cents // 100}.{cents % 100:02d}"
