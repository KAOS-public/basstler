"""The words and signs of the language."""

import re

SPACES = " \t\r"
RESERVED_WORDS = frozenset({"table", "end", "from", "select"})

_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_COUNT = re.compile(r"[0-9]+")
# Inside the quotes, a double quote is written twice.
_QUOTED = re.compile(r'"[^"]*(?:""[^"]*)*"')
# A cell of a row, up to its comma or the end of the line. It is quoted only if
# nothing but spaces stands around the quotes; else its quotes are ordinary.
_CELL = re.compile(
    rf"[{SPACES}]*(?:(?P<quoted>{_QUOTED.pattern})[{SPACES}]*|(?P<plain>[^,]*))"
    r"(?=,|\Z)"
)
# The first alternative that matches wins, so longer forms stand first.
_TOKEN = re.compile(
    "|".join(
        [
            _QUOTED.pattern,
            r"-?[0-9]+\.[0-9]+",
            r"-[0-9]+",
            r"[A-Za-z0-9_]+",
            # The use of a value given at the start.
            rf"\${_NAME.pattern}",
            r"[!<>]=",
            rf"[^{SPACES}]",
        ]
    )
)


def has_name_form(word):
    """Tells whether the word is formed like a name; it may be reserved."""
    return _NAME.fullmatch(word) is not None


def is_name(word):
    return has_name_form(word) and word not in RESERVED_WORDS


def is_value_use(word):
    """Tells whether the word is a `$` with the name of a value behind it."""
    return word.startswith("$") and has_name_form(word[1:])


def name_key(name):
    """Returns what is equal for two names exactly if they are the same name."""
    # Names are ASCII. A header cell that is not must not be folded into one,
    # as lower() turns the Kelvin sign into the letter k.
    return name.lower() if name.isascii() else name


def is_number(word):
    return _NUMBER.fullmatch(word) is not None


def is_count(word):
    return _COUNT.fullmatch(word) is not None


def is_quoted(word):
    return _QUOTED.fullmatch(word) is not None


def unquoted(word):
    """Returns the text that a quoted word stands for."""
    return word[1:-1].replace('""', '"')


def quoted(text):
    """Returns the text in double quotes, as unquoted() reads it."""
    doubled = text.replace('"', '""')
    return f'"{doubled}"'


def row_cells(line):
    """Yields (quoted, plain) for every cell of a row; one of the two is None.

    A quoted cell keeps its quotes, a plain one has no spaces around it.
    """
    start = 0
    while start <= len(line):
        cell = _CELL.match(line, start)
        plain = cell["plain"]
        yield cell["quoted"], None if plain is None else plain.strip(SPACES)
        # The next cell starts behind the comma.
        start = cell.end() + 1


def tokenize(line):
    """Splits a line into words, numbers, quoted texts and signs."""
    return [match.group() for match in _TOKEN.finditer(line)]
