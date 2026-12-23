"""
Pairs the calls two runs recorded and tells what they did differently from what differs in
every run.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from typing import Any

from basstler.behaviour_diff.functions import ComparedFunction
from basstler.behaviour_diff.probe.snapshot import NodeKey, NodeKind
from basstler.behaviour_diff.runs import RecordedCall, Recording
from basstler.behaviour_diff.value_difference import (
    RunTextRemover,
    ValueComparison,
    ValueDifference,
    ValuePath,
)

# %% a call without what belongs to its run


class OutcomePart(StrEnum):
    """
    The parts of what a call did.
    """

    ENDING = "ending"
    VALUE = "result"
    YIELDED = "yielded"
    CHANGED = "arguments afterwards"
    EFFECTS = "effects"


@dataclass(frozen=True, eq=False)
class CleanedCall:
    """
    A recorded call without the text that belongs to its run alone.
    """

    call: RecordedCall
    """
    The call.
    """

    original_arguments: dict[str, Any] = field(default_factory=dict)
    """
    Its arguments as they were recorded.
    """

    @cached_property
    def input_text(self) -> str:
        """
        Its arguments as text, to find equal ones.
        """
        return json.dumps(list(self.call.arguments.values()))

    @cached_property
    def input_value(self) -> dict[str, Any]:
        """
        Its arguments as one value.
        """
        return self.joined(self.call.arguments)

    def outcome(self, changed_arguments: Iterable[str]) -> dict[str, Any]:
        """
        :param changed_arguments: The arguments either of two calls changed.
        :return: What it did as one value.
        """
        call = self.call
        return self.joined(
            {
                OutcomePart.ENDING: call.ending,
                OutcomePart.VALUE: call.value,
                OutcomePart.YIELDED: self.listed(call.yielded),
                OutcomePart.CHANGED: self.joined(
                    {
                        name: call.changed.get(name, call.arguments.get(name))
                        for name in changed_arguments
                    }
                ),
                OutcomePart.EFFECTS: self.listed(
                    [
                        self.joined({kind: detail})
                        if kind.startswith("printed")
                        else self.listed([kind, detail])
                        for kind, detail in call.effects
                    ]
                ),
            }
        )

    @staticmethod
    def joined(fields: dict[str, Any]) -> dict[str, Any]:
        """
        :return: *fields* as one value.
        """
        return {
            NodeKey.KIND: NodeKind.OBJECT,
            NodeKey.TYPE: "",
            NodeKey.FIELDS: fields,
        }

    @staticmethod
    def listed(items: list[Any]) -> dict[str, Any]:
        """
        :return: *items* as one value.
        """
        return {
            NodeKey.KIND: NodeKind.LIST,
            NodeKey.ITEMS: [
                {NodeKey.KIND: NodeKind.LIST, NodeKey.ITEMS: item}
                if isinstance(item, list)
                else item
                for item in items
            ],
        }

    def with_argument_names(self, names: Sequence[str]) -> CleanedCall:
        """
        :param names: The names the other side's call gives its arguments.
        :return: The call with its arguments under those names where there are as many
            others, so a renamed parameter is no difference.
        """
        own = list(self.call.arguments)
        if own == list(names) or len(own) != len(names) or set(own) == set(names):
            return self
        renamed = dict(zip(own, names, strict=True))
        return CleanedCall(
            replace(
                self.call,
                arguments={
                    renamed[name]: item for name, item in self.call.arguments.items()
                },
                changed={
                    renamed[name]: item for name, item in self.call.changed.items()
                },
            )
        )


# %% two calls of one input


@dataclass(frozen=True)
class CallPair:
    """
    Two calls of one function for one test.
    """

    first: CleanedCall
    """
    The call of the first run.
    """

    second: CleanedCall
    """
    The call of the second run, its arguments named as those of the first.
    """

    @cached_property
    def input_differences(self) -> tuple[ValueDifference, ...]:
        """
        Where their arguments differ.
        """
        return tuple(
            ValueComparison(
                before=self.first.input_value, after=self.second.input_value
            ).differences()
        )

    @cached_property
    def has_one_input(self) -> bool:
        """
        Whether they were given the same, but for fields one side's classes do not have.
        """
        return all(each.is_field_of_one_side for each in self.input_differences)

    @cached_property
    def outcome_differences(self) -> tuple[ValueDifference, ...]:
        """
        Where what they did differs, apart from the fields their arguments already
        differed in.
        """
        changed = {**self.first.call.changed, **self.second.call.changed}
        given = [
            (OutcomePart.CHANGED, *each.path)
            for each in self.input_differences
            if each.is_field_of_one_side
        ]
        return tuple(
            each
            for each in ValueComparison(
                before=self.first.outcome(changed), after=self.second.outcome(changed)
            ).differences()
            if each.path not in given
        )

    @property
    def noise(self) -> tuple[ValuePath, ...]:
        """
        Where two runs of the same code differ, in what is given and in what is done.
        """
        return tuple(
            each.path for each in (*self.input_differences, *self.outcome_differences)
        )


@dataclass(frozen=True, kw_only=True)
class CallPairing:
    """
    The calls of one function in two runs.
    """

    first: Sequence[CleanedCall]
    """
    Those of the first run, in order.
    """

    second: Sequence[CleanedCall]
    """
    Those of the second run, in order.
    """

    def pairs(self) -> Iterator[CallPair]:
        """
        :return: Each call with its counterpart for the same test: the next one given
            equal arguments, then the next given the same but for fields one side lacks,
            then the next left.
        """
        by_test: dict[str, list[CleanedCall]] = defaultdict(list)
        for call in self.second:
            by_test[call.call.test].append(call)
        waiting = []
        for call in self.first:
            candidates = by_test[call.call.test]
            equal = next(
                (each for each in candidates if each.input_text == call.input_text),
                None,
            )
            if equal is None:
                waiting.append(call)
                continue
            candidates.remove(equal)
            yield self.pair(call, equal)
        for call in waiting:
            candidates = by_test[call.call.test]
            pairs = (self.pair(call, each) for each in candidates)
            alike = next((pair for pair in pairs if pair.has_one_input), None)
            if alike is None and candidates:
                alike = self.pair(call, candidates[0])
            if alike is not None:
                candidates[:] = [
                    each for each in candidates if each.call is not alike.second.call
                ]
                yield alike

    @staticmethod
    def pair(first: CleanedCall, second: CleanedCall) -> CallPair:
        """
        :return: Two calls, the first one's arguments named as the second one's.
        """
        return CallPair(first.with_argument_names(list(second.call.arguments)), second)


# %% what two runs of each side say about one function


class CallVerdict(StrEnum):
    """
    What is known about one call made before and after the change.
    """

    SAME = "same"
    DIFFERENT = "different"
    OTHER_INPUT = "other input"
    """
    It was given something else, as what calls it changed too.
    """

    NOT_REPEATED = "not repeated"
    """
    A second run of the same code did not make the call, so nothing tells a difference
    from noise.
    """


@dataclass(frozen=True, kw_only=True)
class ComparedCall:
    """
    One call made before and after the change.
    """

    test: str
    """
    The test it ran for, or the name of the replayed call.
    """

    arguments: dict[str, Any]
    """
    What it was given.
    """

    verdict: CallVerdict
    """
    What is known about it.
    """

    differences: tuple[ValueDifference, ...] = ()
    """
    What it did differently, the noise left out.
    """

    hidden_differences: tuple[ValueDifference, ...] = ()
    """
    What was left out as noise.
    """

    runs_the_change: bool = False
    """
    Whether a changed line ran, before or after.
    """


@dataclass(frozen=True, kw_only=True)
class RepeatedRuns:
    """
    One side's code run twice.
    """

    run: Recording
    """
    The run compared with the other side's.
    """

    repetition: Recording
    """
    The run that shows what differs without any change.
    """

    def calls(self, name: str) -> tuple[list[CleanedCall], list[CleanedCall]]:
        """
        :param name: The name a function is reported by.
        :return: Its calls in both runs.
        """
        return self.cleaned(self.run, name), self.cleaned(self.repetition, name)

    @staticmethod
    def cleaned(recording: Recording, name: str) -> list[CleanedCall]:
        """
        :return: The function's calls in one run, without what belongs to the run.
        """
        return [
            RepeatedRuns.cleaned_call(call, recording)
            for call in recording.by_function.get(name, ())
        ]

    @staticmethod
    def cleaned_call(call: RecordedCall, recording: Recording) -> CleanedCall:
        """
        :return: One call, without what belongs to the run that recorded it.
        """
        remover = RunTextRemover(places=recording.places)
        return CleanedCall(
            replace(
                call,
                arguments=remover.value(call.arguments),
                changed=remover.value(call.changed),
                value=remover.value(call.value),
                yielded=remover.value(call.yielded),
                effects=remover.value(call.effects),
            ),
            original_arguments=call.arguments,
        )


@dataclass(frozen=True, kw_only=True)
class SideComparison:
    """
    Compares the calls of one function before and after a change.
    """

    function: ComparedFunction
    """
    The function.
    """

    base: RepeatedRuns
    """
    The runs of the code before the change.
    """

    head: RepeatedRuns
    """
    The runs of the code after the change.
    """

    def compared_calls(self) -> Iterator[ComparedCall]:
        """
        :return: Each call both sides made.
        """
        base, base_repetition = self.base.calls(self.function.name)
        head, head_repetition = self.head.calls(self.function.name)
        base_repeated = self.counterparts(base, base_repetition)
        head_repeated = self.counterparts(head, head_repetition)
        for pair in CallPairing(first=base, second=head).pairs():
            yield self.compared(
                pair,
                base_repeated.get(pair.first.call.moment),
                head_repeated.get(pair.second.call.moment),
            )

    @staticmethod
    def counterparts(
        run: list[CleanedCall], repetition: list[CleanedCall]
    ) -> dict[int, CallPair]:
        """
        :return: The pair each call of a run makes with the repetition's, by its start.
        """
        return {
            pair.first.call.moment: pair
            for pair in CallPairing(first=run, second=repetition).pairs()
        }

    def compared(
        self,
        pair: CallPair,
        base_repeated: CallPair | None,
        head_repeated: CallPair | None,
    ) -> ComparedCall:
        """
        :param pair: A call before and after the change.
        :param base_repeated: The call before the change with its repetition.
        :param head_repeated: The call after the change with its repetition.
        :return: What is known about it.
        """
        base_lines, head_lines = self.function.changed_lines
        known = ComparedCall(
            test=pair.first.call.test,
            arguments=pair.second.call.arguments,
            verdict=CallVerdict.SAME,
            runs_the_change=not (
                base_lines.isdisjoint(pair.first.call.lines)
                and head_lines.isdisjoint(pair.second.call.lines)
            ),
        )
        repeated = [each for each in (base_repeated, head_repeated) if each is not None]
        noise = [path for each in repeated for path in each.noise]
        if not all(
            self.is_noise(each, noise)
            for each in pair.input_differences
            if not each.is_field_of_one_side
        ):
            return replace(known, verdict=CallVerdict.OTHER_INPUT)
        if not repeated:
            return replace(known, verdict=CallVerdict.NOT_REPEATED)
        shown = [
            each for each in pair.outcome_differences if not self.is_noise(each, noise)
        ]
        if len(repeated) == 2:
            again = CallPair(base_repeated.second, head_repeated.second)
            if again.has_one_input:
                shown = [
                    each
                    for each in shown
                    if any(
                        other.overlaps(each.path) for other in again.outcome_differences
                    )
                ]
        return replace(
            known,
            verdict=CallVerdict.DIFFERENT if shown else CallVerdict.SAME,
            differences=tuple(shown),
            hidden_differences=tuple(
                each for each in pair.outcome_differences if each not in shown
            ),
        )

    @staticmethod
    def is_noise(difference: ValueDifference, noise: Iterable[ValuePath]) -> bool:
        """
        :return: Whether the same code already differs there from run to run.
        """
        return any(difference.overlaps(path) for path in noise)


# %% what one way of getting calls shows


class CallSource(StrEnum):
    """
    The ways of getting calls to compare.
    """

    BOTH_RUNS = "A"
    """
    The same tests run on both commits.
    """

    REPLAY = "B"
    """
    Calls recorded on the base, made again on both commits outside the tests.
    """

    MADE_UP = "C"
    """
    New inputs near the recorded ones, given to both commits.
    """


@dataclass(frozen=True, kw_only=True)
class SourceFinding:
    """
    What the calls of one source show about one function.
    """

    source: CallSource
    """
    Where the calls come from.
    """

    calls: tuple[ComparedCall, ...] = ()
    """
    The calls made on both sides.
    """

    obstacles: Counter[str] = field(default_factory=Counter)
    """
    How many calls could not be compared, by the reason.
    """

    def with_verdict(self, verdict: CallVerdict) -> tuple[ComparedCall, ...]:
        """
        :return: The calls of that verdict.
        """
        return tuple(call for call in self.calls if call.verdict is verdict)

    @property
    def shows_difference(self) -> bool:
        """
        Whether a call did something else after the change.
        """
        return bool(self.with_verdict(CallVerdict.DIFFERENT))

    @property
    def says_something(self) -> bool:
        """
        Whether a call did the same or something else after the change.
        """
        return self.shows_difference or bool(self.with_verdict(CallVerdict.SAME))
