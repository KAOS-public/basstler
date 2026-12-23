"""Names, such as titles and names of ingredients, and when two are the same."""

import re
from dataclasses import dataclass, field

BLANKS = " \t"


@dataclass(frozen=True)
class Name:
    """A name from a text or a call.

    Names that differ only in capital and small letters or in blanks are equal
    and hash alike. str() gives the spelling to print. A dict or set keeps the
    spelling that was put in first.
    """

    spelling: str = field(compare=False)  # as written, one space between words
    key: str = field(init=False, repr=False)  # what is compared

    def __post_init__(self):
        words = re.split(f"[{BLANKS}]+", self.spelling.strip(BLANKS))
        spelling = " ".join(words)
        # object.__setattr__ is how a frozen dataclass sets its own fields.
        object.__setattr__(self, "spelling", spelling)
        # lower(), not casefold(): "ß" is not "SS".
        object.__setattr__(self, "key", spelling.lower())

    def __str__(self):
        return self.spelling
