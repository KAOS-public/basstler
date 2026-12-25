"""The notes of a text, defined by ".note" and referred to as "[^label]"."""

import re

import names

# What may be a reference: it is one if a name stands inside.
REFERENCE = re.compile(r"\[\^([^\[\]]*)\]")


class GivenTwice(Exception):
    """A label that was defined before; holds the label as written."""


class Notes:
    """The notes that were defined and referred to so far."""

    def __init__(self):
        self._texts = {}  # By the key of the label.
        # By the key of the label, in the order of the numbers: the number, and
        # the line number and label of the first reference.
        self._references = {}

    def define(self, label, text):
        """Give the label its text; raises names.BadName and GivenTwice."""
        key = names.key(label)
        if key in self._texts:
            raise GivenTwice(label)
        self._texts[key] = text

    def put_numbers(self, line_number, line):
        """Replace each reference in the line by the number of its note."""
        return REFERENCE.sub(
            lambda match: self._numbered(line_number, match), line)

    def _numbered(self, line_number, match):
        label = match[1]
        if not names.is_name(label):
            return match[0]
        number, *_ = self._references.setdefault(
            names.key(label),
            (len(self._references) + 1, line_number, label))
        return f"[{number}]"

    def first_unknown(self):
        """Return the line number and label of the first reference without a
        note, or None if there is none.
        """
        return next(
            ((line_number, label)
             for key, (_, line_number, label) in self._references.items()
             if key not in self._texts), None)

    def referred(self):
        """Yield the line number of the first reference, the printed marker and
        the words of each note that is referred to, by number.

        All of these notes must have been defined.
        """
        for key, (number, line_number, _) in self._references.items():
            yield line_number, f"[{number}] ", self._texts[key].split()
