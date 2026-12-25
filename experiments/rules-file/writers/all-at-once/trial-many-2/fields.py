"""The fields of requests. A parser returns None for a value that does not fit."""
import re
from dataclasses import dataclass
from datetime import date
from typing import Callable

from model import STATUSES, Refused


@dataclass(frozen=True)
class Field:
    name: str
    parse: Callable
    is_required: bool

    def read(self, request):
        raw = request.get(self.name)
        if raw is None and not self.is_required:
            return None
        value = None if raw is None else self.parse(raw)
        if value is None:
            raise Refused(f"bad {self.name}")
        return value


def required(name, parse):
    return Field(name, parse, True)


def optional(name, parse):
    return Field(name, parse, False)


def whole(lowest, highest=None):
    def parse(value):
        if type(value) is not int or value < lowest:
            return None
        return value if highest is None or value <= highest else None
    return parse


def text_matching(pattern):
    def parse(value):
        fits = isinstance(value, str) and re.fullmatch(pattern, value, re.DOTALL)
        return value if fits else None
    return parse


def parse_name(value):
    if not isinstance(value, str):
        return None
    tidy = " ".join(part for part in value.split(" ") if part)
    return tidy if 1 <= len(tidy) <= 40 else None


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def parse_flag(value):
    return value if isinstance(value, bool) else None


ROOM = text_matching(r"[a-z0-9]{1,20}")
PHONE = text_matching(r".{1,30}")
STATUS = text_matching("|".join(STATUSES))
NAME = parse_name
DATE = parse_date
EXTRA_BED = parse_flag
PRICE = whole(0, 1_000_000)
PERSONS = whole(1, 20)
BOOKING = whole(1)
