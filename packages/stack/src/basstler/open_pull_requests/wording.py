"""
How findings are put into words.
"""

from __future__ import annotations

from dataclasses import dataclass

# %% lists


@dataclass(frozen=True, kw_only=True)
class NamedFew:
    """
    A list shortened to its first entries, saying how many more there are.
    """

    names: tuple[str, ...]
    """
    Every entry.
    """

    shown_count: int = 3
    """
    How many are written out.
    """

    def __str__(self) -> str:
        """
        :return: The entries as text.
        """
        shown = ", ".join(self.names[: self.shown_count])
        left_out = len(self.names) - self.shown_count
        return f"{shown} and {left_out} more" if left_out > 0 else shown
