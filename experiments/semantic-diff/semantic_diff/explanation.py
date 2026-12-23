"""
A list of actions explaining a change, found by search and checked by replay.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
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
from semantic_diff.kinds import kinds_in_order, recorded_action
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
            recorded_action(record),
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


@dataclass(frozen=True)
class Reached:
    """
    A state of the code with the steps that led to it.
    """

    recognition: Recognition
    """
    The state beside the head.
    """

    steps: tuple[Step, ...] = ()
    """
    The steps from the base.
    """

    @property
    def code(self) -> CodeBase:
        """
        The state.
        """
        return self.recognition.state

    def with_step(self, step: Step) -> Reached:
        """
        :param step: One more step.
        :return: The state after it.
        """
        changed = Recognition(step.apply(self.code), self.recognition.head)
        return Reached(changed, (*self.steps, step))


@dataclass(frozen=True)
class ExplanationSearch:
    """
    Finds actions leading from a base to a head by trying what each kind recognises and
    keeping what brings the code closer to the head.
    """

    base: CodeBase
    """
    The code to start from.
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

    most_searches: int = 3
    """
    How often the search starts again without what did not help in the end.
    """

    rejected: frozenset[str] = frozenset()
    """
    The sentences of the actions not to try.
    """

    def explanation(self) -> Explanation:
        """
        :return: The actions found once no kind brings the code closer to the head.
        """
        reached = self.reached()
        possible = reached.recognition.matcher.possible_pairs
        return Explanation(
            self.judged(reached.steps),
            tuple(PossibleMatch.from_pair(pair) for pair in possible),
        )

    def reached(self) -> Reached:
        """
        :return: The state closest to the head that was found, without steps that leave
            as many lines to read as before.
        """
        reached = Reached(Recognition(self.base, self.head))
        for _ in range(self.most_rounds):
            before = reached
            for kind in kinds_in_order():
                reached = self.with_kind(reached, kind)
            if len(reached.steps) == len(before.steps):
                break
        reached = self.without_idle_steps(reached)
        idle = frozenset(step.action.sentence for step in self.idle_steps(reached))
        if not idle or self.most_searches <= 1:
            return reached
        again = replace(
            self,
            rejected=self.rejected | idle,
            most_searches=self.most_searches - 1,
        ).reached()
        return min(again, reached, key=self.reading_cost)

    def with_kind(self, reached: Reached, kind: type[Action]) -> Reached:
        """
        :param reached: The state reached so far.
        :param kind: A kind of action.
        :return: The state after every action of that kind that helps.
        """
        while True:
            touched: frozenset[PurePosixPath] = frozenset()
            pending = list(kind.recognise(reached.recognition))
            while pending:
                action = pending.pop(0)
                changed = self.changed_by(action, reached.code)
                files = (
                    self.changed_files(reached.code, changed)
                    if changed
                    else frozenset()
                )
                if files & touched:
                    continue
                step = self.helpful_step(action, reached.code, changed, files)
                if step is None:
                    pending = [*action.parts, *pending]
                    continue
                touched |= files
                reached = reached.with_step(step)
            if not touched:
                return reached

    @staticmethod
    def changed_files(before: CodeBase, after: CodeBase) -> frozenset[PurePosixPath]:
        """
        :param before: A state.
        :param after: A later one.
        :return: The files that are not the same in both.
        """
        return frozenset(
            path
            for path in before.files.keys() | after.files.keys()
            if before.files.get(path) is not after.files.get(path)
        )

    def changed_by(self, action: Action, code: CodeBase) -> CodeBase | None:
        """
        :param action: An action a kind recognised.
        :param code: The state reached so far.
        :return: The code after the action, ``None`` when it cannot be made or is not to
            be tried.
        """
        if len(action.sentence) > LONGEST_SENTENCE or action.sentence in self.rejected:
            return None
        return action.apply(code)

    def helpful_step(
        self,
        action: Action,
        code: CodeBase,
        changed: CodeBase | None,
        files: frozenset[PurePosixPath],
    ) -> Step | None:
        """
        :param action: An action a kind recognised.
        :param code: The state reached so far.
        :param changed: The code after the action.
        :param files: The files it changes.
        :return: The action with the layout it completes, ``None`` when the code is not
            closer to the head with it.
        """
        if changed is None:
            return None
        step = self.laid_out_step(action, changed, files)
        laid_out = step.layout.apply(changed)
        if self.distance(laid_out, files) >= self.distance(code, files):
            return None
        return step

    def laid_out_step(
        self, action: Action, changed: CodeBase, files: frozenset[PurePosixPath]
    ) -> Step:
        """
        :param action: An action.
        :param changed: The code after it.
        :param files: The files it changes.
        :return: The action with the layout of the statements it completes.
        """
        layout = layout_towards(changed, self.head, files)
        return Step(action, Layout() if layout.apply(changed) is None else layout)

    @cached_property
    def distances(self) -> dict[tuple[str, str], Distance]:
        """
        How far each two texts compared so far are from each other.
        """
        return {}

    def distance(
        self, code: CodeBase, files: frozenset[PurePosixPath] | None = None
    ) -> Distance:
        """
        :param code: Some state of the code.
        :param files: The files to compare, ``None`` for all.
        :return: How far those files are from the head.
        """
        total = Distance()
        if files is None:
            files = frozenset(code.files.keys() | self.head.files.keys())
        for path in sorted(files):
            texts = tuple(
                one.files[path].text if path in one.files else ""
                for one in (code, self.head)
            )
            if texts not in self.distances:
                self.distances[texts] = FileDifference(*texts).distance
            total += self.distances[texts]
        return total

    # %%% leaving out what does not help in the end

    def reading_cost(self, reached: Reached) -> int:
        """
        :param reached: A state with its steps.
        :return: How much there is to read: the lines left, and each step as one more.
        """
        return self.distance(reached.code).lines + len(reached.steps)

    def idle_steps(self, reached: Reached) -> list[Step]:
        """
        :param reached: The state reached.
        :return: The steps after which there are as many lines to read as before.
        """
        codes = [self.base]
        for step in reached.steps:
            codes.append(step.apply(codes[-1]))
        lines = [self.distance(code).lines for code in codes]
        return [
            step
            for step, before, after in zip(
                reached.steps, lines, lines[1:], strict=False
            )
            if after >= before
        ]

    def without_idle_steps(self, reached: Reached) -> Reached:
        """
        :param reached: The state reached.
        :return: The state without the steps that leave as many lines to read as before.
        """
        idle = self.idle_steps(reached)
        shorter = self.replayed(
            [
                step.action
                for step in reached.steps
                if not any(step is one for one in idle)
            ]
        )
        if shorter is None:
            return reached
        return min(shorter, reached, key=self.reading_cost)

    def replayed(self, actions: list[Action]) -> Reached | None:
        """
        :param actions: Actions to apply to the base.
        :return: The state after them, laid out as the head, ``None`` when one cannot be
            made any more.
        """
        reached = Reached(Recognition(self.base, self.head))
        for action in actions:
            changed = action.apply(reached.code)
            if changed is None:
                return None
            files = self.changed_files(reached.code, changed)
            reached = reached.with_step(self.laid_out_step(action, changed, files))
        return reached

    def judged(self, steps: tuple[Step, ...]) -> tuple[Step, ...]:
        """
        :param steps: Steps from the base.
        :return: The steps with what each does to behaviour.
        """
        code, judged = self.base, []
        for step in steps:
            changed = step.apply(code)
            transition = Transition(code, changed, self.head, self.repository)
            judged.append(replace(step, judgement=step.action.judge(transition)))
            code = changed
        return tuple(judged)
