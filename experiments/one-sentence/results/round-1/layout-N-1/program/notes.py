"""The notes of a text: their definitions, the references and their numbers."""
import re
from dataclasses import dataclass

from errors import TextError
from fill import hang
from names import NAME, name_key

REFERENCE = re.compile(rf"\[\^({NAME})\]")
# The line above the notes at the end of the output.
SEPARATOR = "-" * 10


class GivenTwice(Exception):
    """A note is defined again; its message is the label as written."""


@dataclass
class Reference:
    """The first reference to a note."""

    number: int
    line_number: int
    name: str


class Notes:
    """All notes of one text, wherever they are defined or referred to."""

    def __init__(self):
        # The text of each defined note, by the key of its label.
        self.texts = {}
        # By the same key, in the order of their numbers.
        self.references = {}

    def define(self, name, text):
        """Keep the text of a note; raise BadName or GivenTwice."""
        key = name_key(name)
        if key in self.texts:
            raise GivenTwice(name)
        self.texts[key] = text

    def number_words(self, words):
        """Return the texts of the words, each reference as its number.

        The words of the whole text must come in the order of the input.
        """
        return [self.number_word(word) for word in words]

    def number_word(self, word):
        def replace(match):
            return f"[{self.number_of(match[1], word.line_number)}]"

        return REFERENCE.sub(replace, word.text)

    def number_of(self, name, line_number):
        new = Reference(len(self.references) + 1, line_number, name)
        return self.references.setdefault(name_key(name), new).number

    def missing_error(self):
        """Return the error of the first reference without a note, or None."""
        for key, reference in self.references.items():
            if key not in self.texts:
                return TextError(reference.line_number,
                                 f"unknown note: {reference.name}")
        return None

    def lay_out(self, width):
        """Return the notes referred to, which all must be defined.

        Without references there are no lines.
        """
        lines = [line for key, reference in self.references.items()
                 for line in lay_out_note(reference.number,
                                          self.texts[key], width)]
        return [SEPARATOR, *lines] if lines else []


def lay_out_note(number, text, width):
    start = f"[{number}] "
    return hang(start, text.split(), width - len(start))
