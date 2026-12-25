"""Argument checks; each raises InvalidValue for a bad value."""

import datetime
import re

from payerrors import InvalidValue

MONTH = r"20[0-9]{2}-(0[1-9]|1[0-2])"


def require(condition):
    if not condition:
        raise InvalidValue()


def text(value):
    require(isinstance(value, str) and value != "")


def integer(value, low, high=None):
    require(isinstance(value, int) and not isinstance(value, bool))
    require(value >= low and (high is None or value <= high))


def boolean(value):
    require(isinstance(value, bool))


def month(value):
    require(isinstance(value, str) and re.fullmatch(MONTH, value))


def date(value):
    require(isinstance(value, str) and re.fullmatch(MONTH + r"-[0-9]{2}", value))
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise InvalidValue() from None


def year(value):
    integer(value, 2000, 2099)


def tax_bands(bands):
    require(isinstance(bands, list) and bands)
    for band in bands:
        require(isinstance(band, list) and len(band) == 2)
        integer(band[0], 0)
        integer(band[1], 0, 100)
    starts = [start for start, _ in bands]
    require(starts[0] == 0)
    require(all(low < high for low, high in zip(starts, starts[1:])))
