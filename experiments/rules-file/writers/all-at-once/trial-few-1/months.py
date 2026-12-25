"""Calculations with months written as "YYYY-MM"."""

FIRST_MONTH = "2000-01"


def number(month):
    return int(month[:4]) * 12 + int(month[5:7]) - 1


def name(month_number):
    year, index = divmod(month_number, 12)
    return f"{year:04d}-{index + 1:02d}"


def following(month):
    return name(number(month) + 1)


def span(first, last):
    """All months from first to last, both included."""
    return [name(n) for n in range(number(first), number(last) + 1)]


def of_year(year):
    return span(f"{year}-01", f"{year}-12")
