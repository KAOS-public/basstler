"""Notes: texts that are referred to by label and listed at the end."""

import re
from dataclasses import dataclass, field

from layout import hanging_lines
from values import NAME

REFERENCE = re.compile(rf"\[\^({NAME})\]")
# The line that stands above the notes.
SEPARATOR_LINE = "-" * 10


@dataclass
class Reference:
    """The first reference to a note."""

    number: int
    # As written there; an error names it so.
    label: str
    line_number: int


@dataclass
class Notes:
    """The notes of the whole text; as a block, it lists those referred to.

    Capital and small letters in a label are the same.
    """

    # The words of each note by label.
    texts: dict[str, list[str]] = field(default_factory=dict)
    # By label, in the order of the numbers.
    references: dict[str, Reference] = field(default_factory=dict)

    def define(self, label, words):
        """Keep the note; return False if the label already has one."""
        key = label.lower()
        if key in self.texts:
            return False
        self.texts[key] = words
        return True

    def put_numbers(self, words, line_number):
        """Return the words with each reference replaced by its number."""

        def numbered(match):
            return f"[{self.number(match[1], line_number)}]"

        return [REFERENCE.sub(numbered, word) for word in words]

    def number(self, label, line_number):
        """Return the number of the note, giving it the next one if new."""
        new = Reference(len(self.references) + 1, label, line_number)
        return self.references.setdefault(label.lower(), new).number

    def first_unknown(self):
        """Return the first reference that has no note, or None."""
        unknown = (
            reference
            for key, reference in self.references.items()
            if key not in self.texts
        )
        return next(unknown, None)

    def lines(self, width):
        if not self.references:
            return []
        lines = [SEPARATOR_LINE]
        for key, reference in self.references.items():
            start = f"[{reference.number}] "
            lines.extend(hanging_lines(start, self.texts[key], width))
        return lines
