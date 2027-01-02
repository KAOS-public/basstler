"""
What the ranking found wrong with a task, as it is published.
"""

from __future__ import annotations

from krrood.exceptions import DataclassException

from basstler.json_model import ValidatedJSONModel
from basstler.recommender.work_ranker import RankedTask


# %% the finding


class RankingFinding(ValidatedJSONModel):
    """
    Something the owner should fix about a task for the policy to rank it well.
    """

    message: str
    """
    What is wrong.
    """

    correction: str
    """
    How to fix it, empty when nothing is suggested.
    """

    @classmethod
    def from_exception(cls, *, exception: DataclassException) -> RankingFinding:
        """
        :param exception: What the ranking found wrong with a task.
        :return: The finding as published.
        """
        return cls(
            message=exception.error_message(),
            correction=exception.suggest_correction(),
        )

    @classmethod
    def every_finding_of(cls, *, ranked: RankedTask) -> tuple[RankingFinding, ...]:
        """
        :param ranked: A task at its place in the ranking.
        :return: What the ranking found wrong with it, as published.
        """
        return tuple(
            cls.from_exception(exception=finding) for finding in ranked.findings
        )
