"""The fields of a call: checking them, and lists of entries with fields.

A kind of field has check(field, value). It returns (cleaned value, None), or
(None, error answer) if the value is wrong.
"""

from typing import Callable, NamedTuple


class Kind(NamedTuple):
    """A single value: how to clean it and what to answer if it is wrong."""

    clean: Callable  # returns None for a wrong value
    error: str

    def check(self, field, value):
        cleaned = self.clean(value)
        if cleaned is None:
            return None, {"error": self.error, "field": field}
        return cleaned, None


class ListOf(NamedTuple):
    """A list, not empty, of entries that have fields of their own."""

    fields: dict  # the kind of each field of an entry, in the order of description

    def check(self, field, value):
        if not isinstance(value, list) or not value:
            return None, {"error": "bad-list", "field": field}
        entries = []
        for line, entry in enumerate(value, start=1):
            # An entry that is not an object counts as one without fields.
            given = entry if isinstance(entry, dict) else {}
            cleaned, error = check_fields(self.fields, given)
            if error:
                return None, at_line(error, line)
            entries.append(cleaned)
        return entries, None


def check_fields(fields, given):
    """Check the fields in order.

    Return (cleaned values, None), or (None, answer to the first wrong one).
    """
    cleaned = {}
    for field, kind in fields.items():
        cleaned[field], error = kind.check(field, given.get(field))
        if error:
            return None, error
    return cleaned, None


def at_line(error, line):
    """Add to an error answer the position of the entry that caused it."""
    return {**error, "line": line}


def carry_out(entries, run_entry):
    """Run the entries of a list in order, up to the first error.

    Return that error with its line, or None if there was none.
    """
    for line, entry in enumerate(entries, start=1):
        reply = run_entry(entry)
        if "error" in reply:
            return at_line(reply, line)
    return None
