"""Names: titles, ingredients and every other name in a text or a call.

Commands, marks and units are not names.
"""

import re

BLANKS = " \t"


class Name(str):
    """A name as it is printed: as written, with one space between words.

    Two names are equal, also as keys of dicts and sets, if they differ at most
    in capital and small letters and in blanks. Make every name a Name, from a
    text or a call alike: a plain string is compared letter by letter.
    """

    def __new__(cls, written):
        words = re.split(f"[{BLANKS}]+", written.strip(BLANKS))
        return super().__new__(cls, " ".join(words))

    def __eq__(self, other):
        if not isinstance(other, Name):
            return NotImplemented
        # Not casefold(), which would make "ß" the same as "SS".
        return self.lower() == other.lower()

    def __ne__(self, other):
        # str has its own __ne__, which would not ask __eq__.
        equal = self.__eq__(other)
        return equal if equal is NotImplemented else not equal

    def __hash__(self):
        return hash(self.lower())
