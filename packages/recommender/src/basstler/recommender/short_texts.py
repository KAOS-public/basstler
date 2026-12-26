"""
The few words the owner's page shows of a piece of work before they open it.
"""

from __future__ import annotations

from dataclasses import dataclass

# %% how much a reader takes in


@dataclass(frozen=True, kw_only=True)
class FoldedTaskLimits:
    """
    How many words a task shows before it is opened.
    """

    most_words: int = 25
    """
    The most in all, its title and buttons included.
    """

    most_reason_words: int = 8
    """
    The most its reason has.
    """

    words_beside_texts: int = 8
    """
    How many its kind, its size, its state and its buttons usually take.
    """

    @property
    def most_written_words(self) -> int:
        """
        The most a title and a reason written for it have together.
        """
        return self.most_words - self.words_beside_texts
