"""
The pull requests of the experiment, read from data/pull-requests.json.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

EXPERIMENT = Path(__file__).parent
"""
The experiment's directory.
"""

REPOSITORY = EXPERIMENT.parents[1]
"""
The repository's root.
"""

SEED = 20261223
"""
The seed of every random draw, as the protocol fixes it.
"""


class Group(StrEnum):
    """
    What a pull request is used for.
    """

    TUNING = "tuning"
    HELD_OUT = "held-out"
    BUG = "bug"


class SampledPullRequest(ValidatedJSONModel):
    """
    One pull request of the sample.
    """

    number: int
    """
    Its number.
    """

    group: Group
    """
    What it is used for.
    """

    base: str
    """
    The merge commit's first parent.
    """

    head: str
    """
    The merge commit.
    """

    @classmethod
    def of_group(cls, *, group: Group) -> tuple[SampledPullRequest, ...]:
        """
        :return: The pull requests of *group*, by number.
        """
        rows = json.loads(TextFile(path=EXPERIMENT / "data/pull-requests.json").read())
        found = [cls.from_json(data=row) for row in rows]
        return tuple(
            sorted(
                (one for one in found if one.group is group), key=lambda one: one.number
            )
        )
