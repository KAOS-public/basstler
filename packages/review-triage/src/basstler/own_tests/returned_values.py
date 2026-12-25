"""
What the same call of a changed function gave back before and after a change.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from basstler.own_tests.side import ProbeEvent, RunRecord


@dataclass(frozen=True, kw_only=True)
class SameCall:
    """
    What makes two calls the same one.
    """

    case: str
    """
    The test case making it.
    """

    path: str
    """
    The function's file.
    """

    function: str
    """
    The function's qualified name.
    """

    arguments: str
    """
    What it is called with.
    """

    occurrence: int
    """
    How many calls like it the case made before.
    """

    @classmethod
    def results_in(cls, *, run: RunRecord) -> dict[SameCall, ProbeEvent]:
        """
        :return: What each call of one run gave back.
        """
        seen: Counter[tuple[str, ...]] = Counter()
        found = {}
        for event in run.returned:
            key = (event.case, event.path, event.function, event.arguments)
            call = cls(
                case=event.case,
                path=event.path,
                function=event.function,
                arguments=event.arguments,
                occurrence=seen[key],
            )
            found[call] = event
            seen[key] += 1
        return found


@dataclass(frozen=True, kw_only=True)
class ReturnedDifference:
    """
    One call that gives back something else after the change.
    """

    call: SameCall
    """
    The call.
    """

    before: str
    """
    What it gave back before the change.
    """

    after: str
    """
    What it gives back after the change.
    """


class ValuesOutcome(StrEnum):
    """
    What the calls of a changed function show together.
    """

    DIFFERS = "differs"
    """
    At least one call gives back something else.
    """

    NOT_KNOWN = "not known"
    """
    No difference shows, and some call could not be compared in full.
    """

    NO_DIFFERENCE_SEEN = "no difference seen"
    """
    Every call was compared, and none gives back something else.
    """


@dataclass(frozen=True, kw_only=True)
class FunctionValues:
    """
    What the calls of one changed function show.
    """

    path: str
    """
    The function's file.
    """

    function: str
    """
    Its qualified name.
    """

    differences: tuple[ReturnedDifference, ...]
    """
    The calls giving back something else.
    """

    calls_compared: int
    """
    How many calls were made alike on both sides.
    """

    reason_unknown: str
    """
    Why nothing is known where no difference shows, empty when the calls compared gave
    back the same.
    """

    @property
    def outcome(self) -> ValuesOutcome:
        """
        What the calls show together.
        """
        if self.differences:
            return ValuesOutcome.DIFFERS
        if self.reason_unknown:
            return ValuesOutcome.NOT_KNOWN
        return ValuesOutcome.NO_DIFFERENCE_SEEN


@dataclass(frozen=True, kw_only=True)
class ReturnedValues:
    """
    The calls of the changed functions on both sides.
    """

    before: tuple[RunRecord, ...]
    """
    The runs before the change.
    """

    after: tuple[RunRecord, ...]
    """
    The runs after it.
    """

    @cached_property
    def results_before(self) -> tuple[dict[SameCall, ProbeEvent], ...]:
        """
        What each call gave back in each run before the change.
        """
        return tuple(SameCall.results_in(run=run) for run in self.before[:2])

    @cached_property
    def results_after(self) -> tuple[dict[SameCall, ProbeEvent], ...]:
        """
        What each call gave back in each run after the change.
        """
        return tuple(SameCall.results_in(run=run) for run in self.after[:2])

    @staticmethod
    def steady(
        *, runs: tuple[dict[SameCall, ProbeEvent], ...], call: SameCall
    ) -> ProbeEvent | None:
        """
        :return: What *call* gave back, ``None`` when two runs of a side disagree.
        """
        results = [run.get(call) for run in runs]
        if (
            None in results
            or len({(one.values, one.changed_arguments) for one in results}) > 1
        ):
            return None
        return results[0]

    def functions(self) -> Iterator[FunctionValues]:
        """
        :return: What each function that ran on both sides shows.
        """
        calls: dict[tuple[str, str], list[SameCall]] = {}
        for call in self.results_after[0]:
            calls.setdefault((call.path, call.function), []).append(call)
        ran_before = {(call.path, call.function) for call in self.results_before[0]}
        for (path, function), made in calls.items():
            if (path, function) not in ran_before:
                continue
            differences, reasons, compared = [], [], 0
            for call in made:
                if call not in self.results_before[0]:
                    reasons.append("no call is made with the same arguments before")
                    continue
                before = self.steady(runs=self.results_before, call=call)
                after = self.steady(runs=self.results_after, call=call)
                if before is None or after is None:
                    reasons.append("two runs of one side disagree")
                    continue
                if before.not_its_own or after.not_its_own:
                    reasons.append(before.not_its_own or after.not_its_own)
                    continue
                compared += 1
                if before.values != after.values:
                    found = (before.values, after.values)
                elif before.changed_arguments != after.changed_arguments:
                    found = tuple(
                        f"leaves its arguments as {one.changed_arguments or 'they were'}"
                        for one in (before, after)
                    )
                else:
                    reasons += [one.left_out for one in (before, after) if one.left_out]
                    continue
                differences.append(
                    ReturnedDifference(call=call, before=found[0], after=found[1])
                )
            yield FunctionValues(
                path=path,
                function=function,
                differences=tuple(differences),
                calls_compared=compared,
                reason_unknown=Counter(reasons).most_common(1)[0][0] if reasons else "",
            )
