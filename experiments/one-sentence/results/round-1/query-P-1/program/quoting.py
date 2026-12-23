"""Texts in double quotes: each double quote inside is written twice."""

# Unrolled, so that long texts are matched without deep backtracking.
QUOTED_PATTERN = r'"[^"]*(?:""[^"]*)*"'


def unquoted(quoted):
    """Returns the text that stands in double quotes."""
    return quoted[1:-1].replace('""', '"')


def quoted_if_needed(text):
    """Returns a text as a result prints it."""
    needs_quotes = (
        "," in text
        or '"' in text
        or text.startswith(" ")
        or text.endswith(" ")
    )
    if not needs_quotes:
        return text
    doubled = text.replace('"', '""')
    return f'"{doubled}"'
