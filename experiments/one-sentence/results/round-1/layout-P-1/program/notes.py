"""Numbers the references to notes and prints the notes.

A label is a name, so capital and small letters are the same in it.
"""

import re
from typing import NamedTuple

from errors import TextError
from fill import hanging_lines
from names import is_name

# [^...] with no further brackets inside, so also the innermost of nested ones.
REFERENCE = re.compile(r"\[\^([^\[\]]*)\]")
# The line above the notes.
NOTES_RULE = "-" * 10


class NoteList(NamedTuple):
    """The notes that are referred to, printed after all else."""

    texts: list  # In the order of their numbers.


class Reference(NamedTuple):
    """The first reference to a note."""

    number: int
    line_number: int
    label: str  # As written.


class Notes:
    """The notes and references that have been read so far."""

    def __init__(self):
        self.texts = {}  # The text of each note by its label in small letters.
        self.first_references = {}  # By label too, in the order of numbers.

    def define(self, label, text, line_number):
        """Keep the text of a note; a label defined again is a TextError."""
        if label.lower() in self.texts:
            raise TextError(line_number, f"note given twice: {label}")
        self.texts[label.lower()] = text

    def number_references(self, line, line_number):
        """Return the line with every reference replaced by its number."""
        def numbered(match):
            written, label = match[0], match[1]
            if not is_name(label):
                return written
            return f"[{self.number(label, line_number)}]"

        return REFERENCE.sub(numbered, line)

    def number(self, label, line_number):
        """Return the number of the note that is referred to on the line."""
        number = len(self.first_references) + 1
        next_one = Reference(number, line_number, label)
        return self.first_references.setdefault(label.lower(), next_one).number

    def referred(self):
        """Return the texts of the notes that are referred to, by number.

        The first reference without a note raises a TextError.
        """
        for key, reference in self.first_references.items():
            if key not in self.texts:
                problem = f"unknown note: {reference.label}"
                raise TextError(reference.line_number, problem)
        return [self.texts[key] for key in self.first_references]


def note_lines(texts, width):
    """Return the printed lines of the notes with these texts."""
    lines = [NOTES_RULE]
    for number, text in enumerate(texts, start=1):
        lines.extend(hanging_lines(f"[{number}] ", text.split(), width))
    return lines
