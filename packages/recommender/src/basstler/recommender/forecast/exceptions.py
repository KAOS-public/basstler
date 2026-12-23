"""
What the forecast refuses to work with.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException


@dataclass
class NothingLeftToForecast(DataclassException, LookupError):
    """
    Raised when none of the named plans and items holds open work.
    """

    names: tuple[str, ...]
    """
    What was asked for, as ``<plan-id>`` or ``<plan-id>/<item-id>``.
    """

    def error_message(self) -> str:
        return f"No open work is left in, or known as, {', '.join(self.names)}."

    def suggest_correction(self) -> str:
        return (
            "Name a plan by its id or an item as <plan-id>/<item-id>, as the notes "
            "branch spells them; deferred items and experiments are never forecast."
        )


@dataclass
class HistoryTooShort(DataclassException, ValueError):
    """
    Raised when too few days lie behind the forecast to copy the future from.
    """

    known_day_count: int
    """
    How many whole days of history there are.
    """

    needed_day_count: int
    """
    How many the forecast needs.
    """

    def error_message(self) -> str:
        return (
            f"The plans have {self.known_day_count} days of history; a forecast needs "
            f"{self.needed_day_count}."
        )

    def suggest_correction(self) -> str:
        return "Fetch the notes branch with its whole history, or ask again later."
