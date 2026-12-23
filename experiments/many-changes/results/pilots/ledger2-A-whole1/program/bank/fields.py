"""Reading and checking the fields of a command.

When several errors apply, the first one in this order is answered:

  unknown_command, nothing_to_undo, bad_command,    (engine)
  bad_name, bad_amount,                             (here, by PHASES)
  bad_day, unknown_account, unknown_hold,           (in the commands,
  unknown_payment, exists, reserved, same_account,   which must check
  closed, not_allowed, frozen, not_empty,            in this order)
  over_daily_limit, insufficient
"""
from dataclasses import dataclass
from typing import Callable

from .errors import require

PHASES = ("bad_name", "bad_amount", None)
MAX_NAME_LENGTH = 12


@dataclass(frozen=True)
class Field:
    dest: str
    key: str
    error: str | None
    convert: Callable


def read_fields(raw, fields):
    """The checked values of the fields; an absent field reads as None."""
    args = {field.dest: None for field in fields}
    for field in sorted(fields, key=lambda field: PHASES.index(field.error)):
        if field.key in raw:
            args[field.dest] = field.convert(raw[field.key])
    return args


def _name(value):
    trimmed = value.strip()
    require(0 < len(trimmed) <= MAX_NAME_LENGTH, "bad_name")
    return trimmed


def _optional_name(value):
    return None if value is None else _name(value)


def _whole(minimum):
    def convert(value):
        require(type(value) is int and value >= minimum, "bad_amount")
        return value
    return convert


def _optional_whole(minimum):
    whole = _whole(minimum)
    return lambda value: None if value is None else whole(value)


def _receiver_names(receivers):
    return [_name(receiver["account"]) for receiver in receivers]


def _receiver_weights(receivers):
    require(receivers, "bad_amount")
    weight = _whole(1)
    return [weight(receiver["weight"]) for receiver in receivers]


def name(key):
    return Field(key, key, "bad_name", _name)


def optional_name(key):
    return Field(key, key, "bad_name", _optional_name)


def whole(key, minimum):
    return Field(key, key, "bad_amount", _whole(minimum))


def optional_whole(key, minimum):
    return Field(key, key, "bad_amount", _optional_whole(minimum))


def plain(key):
    """A field the command checks itself."""
    return Field(key, key, None, lambda value: value)


RECEIVERS = (
    Field("names", "to", "bad_name", _receiver_names),
    Field("weights", "to", "bad_amount", _receiver_weights),
)
