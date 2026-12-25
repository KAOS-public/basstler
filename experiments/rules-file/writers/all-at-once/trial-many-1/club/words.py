"""Splitting one line of the member file into its words."""
import re

from club.errors import LineError

QUOTED_OR_COMMENT = re.compile(r'("[^"]*"?)|#.*')
WORD = r'(?:"[^"]*"|[^ "]+)'
WELL_SEPARATED = re.compile(rf" *(?:{WORD}(?: +|$))*")


def strip_comment(line):
    """Cut the line before the first # that is outside quoted text."""
    return QUOTED_OR_COMMENT.sub(lambda match: match.group(1) or "", line)


def split_words(line):
    """The words of a line, quoted ones with their quotes."""
    text = strip_comment(line)
    if not WELL_SEPARATED.fullmatch(text):
        raise LineError("bad statement")
    return re.findall(WORD, text)
