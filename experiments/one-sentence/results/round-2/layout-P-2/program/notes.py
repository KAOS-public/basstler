"""The notes of a text and the references to them.

A note has a label, which is a name, and a text. It may be defined anywhere.
The notes that are referred to are numbered in the order of their first
reference and printed after all other output.
"""

import re
from typing import NamedTuple

from blocks import TextError
from filling import fill_after
from names import is_name, key_of, read_name

# "[^" and "]" with no further brackets inside; the group is what is between.
REFERENCE = re.compile(r"\[\^([^\[\]]*)\]")
# The line above the printed notes.
SEPARATOR = "-" * 10


class Reference(NamedTuple):
    """The first reference to a note."""

    number: int
    line_number: int
    # The label as written there.
    label: str


class Notes:
    """Collect the notes of a text and number those that are referred to."""

    def __init__(self):
        # Maps the key of a label to the text of its note.
        self._texts = {}
        # Maps the key of a label to its first reference, in that order.
        self._references = {}

    def define(self, line_number, label, text):
        """Add a note or raise TextError."""
        key = read_name(line_number, label)
        if key in self._texts:
            raise TextError(line_number, "note given twice", label)
        self._texts[key] = text

    def put_numbers(self, line_number, line):
        """Replace each reference on the line by the number of its note."""
        def number_of(match):
            written, label = match.group(0, 1)
            if not is_name(label):
                return written
            return f"[{self._refer_to(line_number, label)}]"

        return REFERENCE.sub(number_of, line)

    def _refer_to(self, line_number, label):
        """Return the number of the note, giving it one at its first use."""
        number = len(self._references) + 1
        first = Reference(number, line_number, label)
        return self._references.setdefault(key_of(label), first).number

    def printed(self, width):
        """Return the lines of the notes referred to, or raise TextError.

        Without references there are no lines. Call this once the whole text
        has been read, as a note may be defined after its references.
        """
        if not self._references:
            return []
        lines = [SEPARATOR]
        for key, reference in self._references.items():
            lines.extend(self._printed_note(key, reference, width))
        return lines

    def _printed_note(self, key, reference, width):
        """Return the lines of one note behind its number."""
        if key not in self._texts:
            raise TextError(
                reference.line_number, "unknown note", reference.label
            )
        words = self._texts[key].split()
        return fill_after(f"[{reference.number}] ", words, width)
