"""
A list of actions explaining a change, found by search and checked by replay.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import Any

from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import (
    LONGEST_SENTENCE,
    Action,
    Judgement,
    Recognition,
    Repository,
    Transition,
)
from semantic_diff.code_base import CodeBase
from semantic_diff.distance import Distance, FileDifference
from semantic_diff.layout import Layout, layout_towards
from semantic_diff.matching import DefinitionPair

# %% the steps


@dataclass(frozen=True)
class Step:
    """
    One action of an explanation, with the layout of the statements it touched.
    """

    action: Action
    """
    The action.
    """

    layout: Layout
    """
    How the head writes the statements whose code the action completed.
    """

    judgement: Judgement | None = None
    """
    What the action does to behaviour, ``None`` until it is judged.
    """

    def apply(self, code: CodeBase) -> CodeBase | None:
        """
        :param code: The code the step starts from.
        :return: The code after it, ``None`` when it cannot be made there.
        """
        changed = self.action.apply(code)
        return None if changed is None else self.layout.apply(changed)

    @property
    def record(self) -> dict[str, Any]:
        """
        The step as JSON.
        """
        return {
            **self.action.record,
            "sentence": self.action.sentence,
            "layout": self.layout.to_json()["lines"],
            "judgement": self.judgement.to_json() if self.judgement else None,
        }

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Step:
        """
        :param record: What :attr:`record` gave.
        :return: The step.
        """
        return cls(
            Action.from_record(record),
            Layout.from_json({"lines": record["layout"]}),
            Judgement.from_json(record["judgement"]) if record["judgement"] else None,
        )


class PossibleMatch(ValidatedJSONModel):
    """
    Two definitions that may be the same one.
    """

    before: str
    """
    The file and address it may have had.
    """

    after: str
    """
    The file and address it may have now.
    """

    similarity: float
    """
    The share of words and signs both have in common, in the same order.
    """

    @classmethod
    def from_pair(cls, pair: DefinitionPair) -> PossibleMatch:
        """
        :param pair: A possible pair.
        :return: It, written for a reader.
        """
        return cls(
            f"{pair.before.file}:{pair.before.address}",
            f"{pair.after.file}:{pair.after.address}",
            round(pair.similarity, 3),
        )


@dataclass(frozen=True)
class Explanation:
    """
    The actions that lead from a base as far towards its head as they can.
    """

    steps: tuple[Step, ...]
    """
    The actions, in the order they are applied.
    """

    possible_matches: tuple[PossibleMatch, ...] = ()
    """
    Definitions that may have been renamed or moved, claimed by no action.
    """

    def replay(self, base: CodeBase) -> CodeBase | None:
        """
        :param base: The code of the base commit.
        :return: The code after every action, ``None`` when one cannot be made.
        """
        code: CodeBase | None = base
        for step in self.steps:
            code = step.apply(code)
            if code is None:
                return None
        return code

    @property
    def record(self) -> dict[str, Any]:
        """
        The explanation as JSON.
        """
        return {
            "steps": [step.record for step in self.steps],
            "possible_matches": [one.to_json() for one in self.possible_matches],
        }

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> Explanation:
        """
        :param record: What :attr:`record` gave.
        :return: The explanation.
        """
        return cls(
            tuple(Step.from_record(step) for step in record["steps"]),
            tuple(PossibleMatch.from_json(one) for one in record["possible_matches"]),
        )


# %% the search


@dataclass
class ExplanationSearch:
    """
    Finds actions leading from a base to a head by trying what each kind recognises and
    keeping what brings the code closer to the head.
    """

    state: CodeBase
    """
    The code reached so far; the base at the start.
    """

    head: CodeBase
    """
    The code to reach.
    """

    repository: Repository
    """
    The whole repository at both commits.
    """

    most_rounds: int = 4
    """
    How often every kind is tried at most.
    """

    def __post_init__(self) -> None:
        self.steps: list[Step] = []
        self.distances: dict[tuple[str, str], Distance] = {}

    def explanation(self) -> Explanation:
        """
        :return: The actions found once no kind brings the code closer to the head.
        """
        for _ in range(self.most_rounds):
            before = len(self.steps)
            for kind in Action.kinds():
                self.try_kind(kind)
            if len(self.steps) == before:
                break
        possible = Recognition(self.state, self.head).matcher.possible_pairs
        return Explanation(
            tuple(self.steps),
            tuple(PossibleMatch.from_pair(pair) for pair in possible),
        )

    def try_kind(self, kind: type[Action]) -> None:
        """
        Keep the actions of one kind that help, looking again as long as one does.

        :param kind: A kind of action.
        """
        has_helped = True
        while has_helped:
            has_helped = False
            for action in list(kind.recognise(self.recognition)):
                has_helped |= self.try_action(action)

    @property
    def recognition(self) -> Recognition:
        """
        The state reached so far beside the head.
        """
        if not (self.steps_seen and self.steps_seen[0] == len(self.steps)):
            self.steps_seen = (len(self.steps), Recognition(self.state, self.head))
        return self.steps_seen[1]

    steps_seen: tuple[int, Recognition] | None = None
    """
    The last state something was recognised in, and after how many steps it was reached.
    """

    def try_action(self, action: Action) -> bool:
        """
        Keep an action if the code is closer to the head with it.

        :param action: An action a kind recognised.
        :return: Whether it is kept.
        """
        if len(action.sentence) > LONGEST_SENTENCE:
            return False
        changed = action.apply(self.state)
        if changed is None:
            return False
        touched = frozenset(
            path
            for path in self.state.files.keys() | changed.files.keys()
            if self.state.files.get(path) != changed.files.get(path)
        )
        layout = layout_towards(changed, self.head, touched)
        laid_out = layout.apply(changed)
        if laid_out is None:
            layout, laid_out = Layout(), changed
        if self.distance(laid_out, touched) >= self.distance(self.state, touched):
            return False
        judgement = action.judge(
            Transition(self.state, laid_out, self.head, self.repository)
        )
        self.steps.append(replace(Step(action, layout), judgement=judgement))
        self.state = laid_out
        return True

    def distance(self, code: CodeBase, files: frozenset[PurePosixPath]) -> Distance:
        """
        :param code: Some state of the code.
        :param files: The files to compare.
        :return: How far those files are from the head.
        """
        total = Distance()
        for path in sorted(files):
            texts = tuple(
                one.files[path].text if path in one.files else ""
                for one in (code, self.head)
            )
            if texts not in self.distances:
                self.distances[texts] = FileDifference(*texts).distance
            total += self.distances[texts]
        return total
