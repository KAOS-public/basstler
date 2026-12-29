"""
Text written as the value of a key in a YAML document.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class PlainTextInterruption(StrEnum):
    """
    What YAML reads within text without quotes as something other than text.
    """

    KEY = ": "
    """
    Ends a key.
    """

    COMMENT = " #"
    """
    Starts a comment.
    """


@dataclass(frozen=True, kw_only=True)
class YAMLText:
    """
    A line of text that a YAML document holds.
    """

    text: str
    """
    The text.
    """

    @property
    def is_plain(self) -> bool:
        """
        Whether the text is several words that YAML certainly reads as they are without
        quotes; a single word may be read as a truth value.
        """
        return (
            self.text[:1].isalpha()
            and " " in self.text
            and self.text == self.text.strip()
            and self.text.isprintable()
            and not any(mark in f"{self.text} " for mark in PlainTextInterruption)
        )

    @property
    def scalar(self) -> str:
        """
        The text as the document writes it, in single quotes unless it is plain; a line
        break in it is read back as a space.

        >>> [YAMLText(text=text).scalar for text in ("Start one item", "One item: start it")]
        ['Start one item', "'One item: start it'"]
        """
        if self.is_plain:
            return self.text
        escaped = self.text.replace("'", "''")
        return f"'{escaped}'"
