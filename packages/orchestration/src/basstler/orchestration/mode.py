"""
The modes an orchestration runs in.
"""

from __future__ import annotations

from enum import StrEnum

# %% the orchestration's mode


class OrchestrationMode(StrEnum):
    """
    How much of accepting the work the user keeps in one orchestration, declared from
    the strictest to the loosest.
    """

    PRODUCTION = "production"
    """
    The user reviews and merges every pull request.
    """

    SEMI_AUTONOMOUS = "semi-autonomous"
    """
    The orchestrator merges a low-risk pull request itself; the user every other one.
    """

    AUTONOMOUS = "autonomous"
    """
    The orchestrator merges pull requests itself, without the user accepting them.
    """

    @property
    def is_reserved_to_owner(self) -> bool:
        """
        Whether only the notes repository's owner may set this mode for a repository.
        """
        return self is not OrchestrationMode.PRODUCTION

    def is_looser_than(self, other: OrchestrationMode) -> bool:
        """
        :param other: The mode compared with.
        :return: Whether this mode leaves the orchestrator more than *other* does.
        """
        modes = list(OrchestrationMode)
        return modes.index(self) > modes.index(other)
