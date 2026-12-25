"""Notes: their texts, the references to them and the list of them."""

import re

from blocks import hang
from errors import TextError
from names import NAME, key_of

# A name in `[^` and `]`.
REFERENCE = re.compile(r"\[\^(" + NAME + r")\]")
# The line above the notes.
NOTES_RULE = "-" * 10


class Notes:
    """The notes of the whole text, numbered as they are first referred to.

    Printed, it is the last part of the output: the notes referred to.
    """

    def __init__(self):
        # The text of each note by the key of its label.
        self.texts = {}
        # By key, in the order of the numbers.
        self.numbers = {}
        # The error for each key if it turns out to have no note, made at its
        # first reference.
        self.missing = {}

    def define(self, note, line_number):
        if note.key in self.texts:
            raise TextError(line_number, f"note given twice: {note.name}")
        self.texts[note.key] = note.text

    def number_of(self, name, line_number):
        """Return the number of the note that `name` refers to in this line."""
        key = key_of(name)
        if key not in self.numbers:
            self.numbers[key] = len(self.numbers) + 1
            self.missing[key] = TextError(line_number, f"unknown note: {name}")
        return self.numbers[key]

    def number_references(self, lines):
        """Replace each reference in the words of the lines by its number.

        The lines of the text have to be passed in their order.
        """
        for line in lines:

            def numbered(match):
                return f"[{self.number_of(match[1], line.number)}]"

            line.words = [REFERENCE.sub(numbered, word) for word in line.words]

    def unknown_errors(self):
        """Return the errors about references without a note, in text order."""
        return [
            error
            for key, error in self.missing.items()
            if key not in self.texts
        ]

    def printed(self, width):
        """Return the lines of the list; every reference must have a note."""
        lines = [
            line
            for key, number in self.numbers.items()
            for line in hang(f"[{number}] ", self.texts[key].split(), width)
        ]
        return [NOTES_RULE, *lines] if lines else []
