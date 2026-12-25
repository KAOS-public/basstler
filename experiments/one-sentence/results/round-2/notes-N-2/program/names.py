"""Names: titles, ingredients and every other name in a text or a call."""
import re
from dataclasses import dataclass, field

BLANKS = " \t"
_BLANK_RUN = re.compile(f"[{BLANKS}]+")


@dataclass(frozen=True, order=True)
class Name:
    """A name from a text or a call; make one of every such name.

    str() gives it as it is to be printed: as written, with one space between
    words. Names are equal, and hash alike, if they differ only in capital and
    small letters or in blanks. A Name never equals a plain str. Names are
    ordered by their small letters, character by character, by Unicode number.
    """

    spelling: str = field(compare=False)
    _key: str = field(init=False, repr=False)

    def __post_init__(self):
        spelling = _BLANK_RUN.sub(" ", self.spelling.strip(BLANKS))
        # The class is frozen, so plain assignment is not possible.
        object.__setattr__(self, "spelling", spelling)
        # lower(), not casefold(): "ß" is not "SS".
        object.__setattr__(self, "_key", spelling.lower())

    def __str__(self):
        return self.spelling
