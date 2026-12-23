"""
Counts what a person found when reading the drawn actions and pull requests.

``python count_checks.py <directory of the checks> <file to write>``.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% what was found


class ActionVerdict(StrEnum):
    """
    What a person said about a drawn action.
    """

    RIGHT = "right"
    """
    The real diff shows what the action says.
    """

    RIGHT_IN_ORDER = "right only read in order"
    """
    It speaks of code that only an earlier action wrote.
    """

    WRONG_CHANGE = "wrong about the change"
    """
    It did not happen so, a number is wrong, or a better account is evident.
    """

    WRONG_BEHAVIOUR = "wrong about behaviour"
    """
    The change happened, but what is said about behaviour, or its reason, is false.
    """

    @property
    def is_wrong(self) -> bool:
        """
        Whether the action counts as wrong under the protocol.
        """
        return self in {self.WRONG_CHANGE, self.WRONG_BEHAVIOUR}


class CheckedAction(ValidatedJSONModel):
    """
    One drawn action with its verdict.
    """

    identifier: str
    """
    The pull request.
    """

    index: int
    """
    The action's place in its list, counted from zero.
    """

    verdict: ActionVerdict
    """
    What the person said.
    """

    reason: str
    """
    What the verdict rests on.
    """


class RenameVerdict(StrEnum):
    """
    What the program made of a rename or move a person found.
    """

    NAMED = "named"
    """
    An action says it.
    """

    OTHERWISE = "described in other words"
    """
    An action says the same without calling it a rename or move.
    """

    UNCERTAIN = "listed as uncertain"
    """
    It is among the possible matches.
    """

    MISSED = "missed"
    """
    Nothing says it.
    """


class FoundRename(ValidatedJSONModel):
    """
    A rename or move a person found in a pull request.
    """

    change: str
    """
    What went where.
    """

    verdict: RenameVerdict
    """
    What the program made of it.
    """

    reason: str
    """
    Where the program says it, or why it does not.
    """


class CheckedPullRequest(ValidatedJSONModel):
    """
    One pull request read in full.
    """

    identifier: str
    """
    The pull request.
    """

    found: tuple[FoundRename, ...]
    """
    Every rename and move in it.
    """

    remark: str = ""
    """
    What else is worth knowing.
    """


# %% the counts


@dataclass(frozen=True)
class Proportion:
    """
    How many of some drawn things have a property.
    """

    count: int
    """
    How many have it.
    """

    total: int
    """
    How many were drawn.
    """

    normal_quantile: float = 1.96
    """
    The standard deviations a 95% interval reaches to each side.
    """

    @property
    def interval(self) -> tuple[float, float]:
        """
        The 95% interval of the share, by Wilson's formula.
        """
        share, squared = self.count / self.total, self.normal_quantile**2
        middle = share + squared / (2 * self.total)
        reach = self.normal_quantile * math.sqrt(
            share * (1 - share) / self.total + squared / (4 * self.total**2)
        )
        scale = 1 + squared / self.total
        return (middle - reach) / scale, (middle + reach) / scale


@dataclass(frozen=True)
class CheckCounts:
    """
    Everything a person checked.
    """

    actions: tuple[CheckedAction, ...]
    """
    The drawn actions.
    """

    pull_requests: tuple[CheckedPullRequest, ...]
    """
    The pull requests read in full.
    """

    @classmethod
    def read_from(cls, directory: Path) -> CheckCounts:
        """
        :param directory: The directory of the checks.
        :return: What it holds.
        """
        actions = json.loads(TextFile(directory / "action_verdicts.json").read())
        renames = json.loads(TextFile(directory / "rename_verdicts.json").read())
        return cls(
            tuple(CheckedAction.from_json(one) for one in actions),
            tuple(CheckedPullRequest.from_json(one) for one in renames),
        )

    @property
    def wrong(self) -> Proportion:
        """
        The actions that count as wrong.
        """
        return Proportion(
            sum(one.verdict.is_wrong for one in self.actions), len(self.actions)
        )

    @property
    def record(self) -> dict[str, Any]:
        """
        The counts as JSON.
        """
        renames = [one for each in self.pull_requests for one in each.found]
        return {
            "actions read": len(self.actions),
            "actions by verdict": Counter(one.verdict for one in self.actions),
            "wrong actions": self.wrong.count,
            "wrong actions, 95% interval": [
                round(bound, 3) for bound in self.wrong.interval
            ],
            "pull requests read in full": len(self.pull_requests),
            "with a rename or move": sum(bool(one.found) for one in self.pull_requests),
            "renames and moves by verdict": Counter(one.verdict for one in renames),
        }


if __name__ == "__main__":
    checks, output = map(Path, sys.argv[1:])
    text = json.dumps(CheckCounts.read_from(checks).record, indent=1)
    TextFile(output).write(text + "\n")
    print(text)
