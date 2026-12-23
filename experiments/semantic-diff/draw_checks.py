"""
Draws the actions and pull requests a person reads.

``python draw_checks.py <directory of explanations> <directory to write to>``.
"""

from __future__ import annotations

import json
import random
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from semantic_diff.action import Judgement
from semantic_diff.records import ExplainedPullRequest


class DrawnAction(ValidatedJSONModel):
    """
    One action to be read against the real diff.
    """

    identifier: str
    """
    The pull request.
    """

    index: int
    """
    The action's place in its list, counted from zero.
    """

    sentence: str
    """
    What it says.
    """

    judgement: Judgement
    """
    What it says about behaviour.
    """


@dataclass(frozen=True)
class CheckDraw:
    """
    The random choice of what to read.
    """

    explained: tuple[ExplainedPullRequest, ...]
    """
    Every explained pull request.
    """

    action_count: int = 100
    """
    How many actions to draw.
    """

    pull_request_count: int = 20
    """
    How many pull requests to read in full.
    """

    seed: int = 20261224
    """
    The seed.
    """

    def actions(self) -> Iterator[DrawnAction]:
        """
        :return: The actions: a pull request is drawn that has one left, then one of
            those left in it.
        """
        generator = random.Random(self.seed)
        left = {
            one.identifier: list(enumerate(one.found.steps))
            for one in self.explained
            if one.found.steps
        }
        for _ in range(self.action_count):
            identifier = generator.choice(sorted(left))
            steps = left[identifier]
            index, step = steps.pop(generator.randrange(len(steps)))
            if not steps:
                del left[identifier]
            yield DrawnAction(identifier, index, step.action.sentence, step.judgement)

    def pull_requests(self) -> list[str]:
        """
        :return: The pull requests to read in full.
        """
        identifiers = sorted(one.identifier for one in self.explained)
        return random.Random(self.seed).sample(identifiers, self.pull_request_count)


if __name__ == "__main__":
    explanations, output = map(Path, sys.argv[1:])
    draw = CheckDraw(tuple(ExplainedPullRequest.all_in(explanations)))
    output.mkdir(parents=True, exist_ok=True)
    for name, drawn in (
        ("drawn_actions.json", [one.to_json() for one in draw.actions()]),
        ("drawn_pull_requests.json", draw.pull_requests()),
    ):
        text = json.dumps(drawn, indent=1, ensure_ascii=False)
        TextFile(output / name).write(text + "\n")
