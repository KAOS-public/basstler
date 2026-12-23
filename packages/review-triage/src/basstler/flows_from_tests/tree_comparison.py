"""
One flow as the base and the head run it, step by step.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum

from basstler.flows_from_tests.call_recorder import StepKind
from basstler.flows_from_tests.call_tree import CallStep
from basstler.flows_from_tests.changed_functions import (
    ChangedFunction,
    FunctionChangeKind,
)

# %% the marks


class StepMark(StrEnum):
    """
    What a change does to one step of a flow.
    """

    ADDED = "added"
    """
    The head takes the step, the base does not.
    """

    REMOVED = "removed"
    """
    The base takes the step, the head does not.
    """

    EDITED = "changed inside"
    """
    Both take the step, and the function's own code differs.
    """

    MOVED = "called in another order"
    """
    Both take the step, at another place among its caller's steps.
    """


@dataclass(frozen=True, kw_only=True)
class ComparedStep:
    """
    One step of a flow with what the change does to it.
    """

    step: CallStep
    """
    The step as the head takes it, or the base when the head does not.
    """

    marks: tuple[StepMark, ...]
    """
    What the change does to it, empty for a step it leaves alone.
    """

    children: tuple[ComparedStep, ...]
    """
    What it calls, a removed step standing where the base took it.
    """

    def walk(self) -> Iterator[ComparedStep]:
        """
        :return: The step and every step below it, in the order they are drawn.
        """
        yield self
        for child in self.children:
            yield from child.walk()


# %% the comparison


@dataclass(frozen=True, kw_only=True)
class TreeComparison:
    """
    Compares what the base and the head run for one test.
    """

    changed_functions: Mapping[str, ChangedFunction]
    """
    The changed functions, by the name a call tree gives them.
    """

    def compared(
        self, *, base: CallStep | None, head: CallStep | None
    ) -> ComparedStep:
        """
        :param base: The test's tree on the base, ``None`` when it cannot run there.
        :param head: The test's tree on the head, ``None`` when it is gone.
        :return: Both as one tree. With one of them alone only the functions that
            changed are marked, as there is no other run to tell a new step by.
        """
        if base is None or head is None:
            return self.unpaired(step=head or base)
        return self.paired(base=base, head=head, is_moved=False)

    def function_marks(self, *, step: CallStep) -> tuple[StepMark, ...]:
        """
        :return: What happened to the function a step calls.
        """
        function = self.changed_functions.get(step.name)
        if function is None or step.kind is not StepKind.FUNCTION:
            return ()
        return (
            {
                FunctionChangeKind.ADDED: StepMark.ADDED,
                FunctionChangeKind.REMOVED: StepMark.REMOVED,
                FunctionChangeKind.EDITED: StepMark.EDITED,
            }[function.kind],
        )

    def unpaired(
        self, *, step: CallStep, mark: StepMark | None = None
    ) -> ComparedStep:
        """
        :param mark: What happened to the step itself, when that is known.
        :return: A step only one of the trees has.
        """
        marks = self.function_marks(step=step)
        if mark is not None:
            marks = (mark, *(each for each in marks if each is StepMark.EDITED))
        return ComparedStep(
            step=step,
            marks=marks,
            children=tuple(self.unpaired(step=child) for child in step.children),
        )

    def paired(
        self, *, base: CallStep, head: CallStep, is_moved: bool
    ) -> ComparedStep:
        """
        :param is_moved: Whether the caller takes the step at another place.
        :return: A step both trees have.
        """
        marks = self.function_marks(step=head)
        if is_moved:
            marks = (*marks, StepMark.MOVED)
        before = {child.identity: child for child in base.children}
        after = {child.identity: child for child in head.children}
        moved = self.moved(
            before=[identity for identity in before if identity in after],
            after=[identity for identity in after if identity in before],
        )
        children: dict[tuple[StepKind, str], ComparedStep] = {
            identity: self.paired(
                base=before[identity], head=child, is_moved=identity in moved
            )
            if identity in before
            else self.unpaired(step=child, mark=StepMark.ADDED)
            for identity, child in after.items()
        }
        order = list(children)
        position = 0
        for identity, child in before.items():
            if identity in after:
                if identity not in moved:
                    position = order.index(identity) + 1
                continue
            children[identity] = self.unpaired(step=child, mark=StepMark.REMOVED)
            order.insert(position, identity)
            position += 1
        return ComparedStep(
            step=head,
            marks=marks,
            children=tuple(children[identity] for identity in order),
        )

    @staticmethod
    def moved(
        *, before: list[tuple[StepKind, str]], after: list[tuple[StepKind, str]]
    ) -> frozenset[tuple[StepKind, str]]:
        """
        :param before: The steps both trees have, in the base's order.
        :param after: The same steps in the head's order.
        :return: Those that changed places with the others.
        """
        kept = {
            identity
            for block in SequenceMatcher(
                None, before, after, autojunk=False
            ).get_matching_blocks()
            for identity in after[block.b : block.b + block.size]
        }
        return frozenset(after) - kept
