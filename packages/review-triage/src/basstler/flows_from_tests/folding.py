"""
Which steps of a compared flow are shown at once, and which are folded away.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from basstler.flows_from_tests.changed_functions import (
    ChangedFunction,
    FunctionChangeKind,
)
from basstler.flows_from_tests.tree_comparison import ComparedStep, StepMark

# %% the drawn lines


@dataclass(frozen=True, kw_only=True)
class DrawnLine(ABC):
    """
    One line of the drawn tree, with the lines below it.
    """

    lines: tuple[DrawnLine, ...]
    """
    The lines below it.
    """

    @property
    @abstractmethod
    def is_open(self) -> bool:
        """
        Whether the lines below it are shown before anything is opened.
        """

    @abstractmethod
    def hidden_steps(self) -> int:
        """
        :return: How many steps opening the line can bring up.
        """

    def shown(self) -> Iterator[DrawnLine]:
        """
        :return: The line and those below it that are shown before anything is opened.
        """
        yield self
        if self.is_open:
            for line in self.lines:
                yield from line.shown()


@dataclass(frozen=True, kw_only=True)
class DrawnStep(DrawnLine):
    """
    A line showing one step.
    """

    compared: ComparedStep
    """
    The step.
    """

    is_on_path: bool
    """
    Whether it is or leads to a changed step drawn here for the first time.
    """

    is_new_here: bool
    """
    Whether it is itself a changed step drawn for the first time.
    """

    @property
    def is_open(self) -> bool:
        return self.is_on_path

    def hidden_steps(self) -> int:
        if self.is_open:
            return 0
        return sum(1 for _ in self.compared.walk()) - 1


@dataclass(frozen=True, kw_only=True)
class DrawnFold(DrawnLine):
    """
    A line standing for several neighbouring steps the change leaves alone.
    """

    lines: tuple[DrawnStep, ...]
    """
    The steps folded away.
    """

    @property
    def is_open(self) -> bool:
        return False

    def hidden_steps(self) -> int:
        return sum(1 for line in self.lines for _ in line.compared.walk())


# %% the ways of folding


@dataclass(kw_only=True)
class ShownChanges:
    """
    The changed steps drawn so far on a page, so that each is drawn in full once.
    """

    changed_functions: Mapping[str, ChangedFunction]
    """
    The changed functions, by the name a call tree gives them.
    """

    drawn: set[tuple[str, str, tuple[StepMark, ...]]] = field(default_factory=set)
    """
    What was drawn: the caller where the call itself changed, the step and its marks.
    """

    def is_first(self, *, step: ComparedStep, caller: str) -> bool:
        """
        :param caller: The name of the step calling it.
        :return: Whether the step changed and was not drawn before; it counts as drawn
            from then on.
        """
        if not step.marks:
            return False
        function = self.changed_functions.get(step.step.name)
        is_function_mark = function is not None and (
            step.marks == (StepMark.EDITED,)
            or function.kind is not FunctionChangeKind.EDITED
        )
        key = "" if is_function_mark else caller, step.step.name, step.marks
        if key in self.drawn:
            return False
        self.drawn.add(key)
        return True


@dataclass(frozen=True, kw_only=True)
class Folding(ABC):
    """
    A way of folding the steps a change leaves alone.
    """

    @abstractmethod
    def shown_beside(self, *, on_path: list[bool]) -> list[bool]:
        """
        :param on_path: Which steps of one caller are or lead to a changed step.
        :return: Which of them get a line of their own.
        """

    def drawn(
        self, *, step: ComparedStep, changes: ShownChanges, caller: str = ""
    ) -> DrawnStep:
        """
        :param changes: The changed steps drawn so far, which is added to.
        :param caller: The name of the step calling it.
        :return: The step and what it calls, folded.
        """
        is_new_here = changes.is_first(step=step, caller=caller)
        children = [
            self.drawn(step=child, changes=changes, caller=step.step.name)
            for child in step.children
        ]
        on_path = [child.is_on_path for child in children]
        return DrawnStep(
            compared=step,
            is_new_here=is_new_here,
            is_on_path=is_new_here or any(on_path),
            lines=self.folded(steps=children, shown=self.shown_beside(on_path=on_path))
            if any(on_path) or is_new_here
            else tuple(children),
        )

    @staticmethod
    def folded(*, steps: list[DrawnStep], shown: list[bool]) -> tuple[DrawnLine, ...]:
        """
        :param shown: Which of *steps* get a line of their own.
        :return: The lines, neighbours without one of their own sharing a fold; a fold
            of one step is the step itself.
        """
        lines: list[DrawnLine] = []
        waiting: list[DrawnStep] = []
        for step, is_shown in [*zip(steps, shown, strict=True), (None, True)]:
            if not is_shown:
                waiting.append(step)
                continue
            if len(waiting) == 1:
                lines.append(waiting[0])
            elif waiting:
                lines.append(DrawnFold(lines=tuple(waiting)))
            waiting = []
            if step is not None:
                lines.append(step)
        return tuple(lines)


class PathOnly(Folding):
    """
    Shows the calls that lead to a changed step.
    """

    def shown_beside(self, *, on_path: list[bool]) -> list[bool]:
        return on_path


class PathAndNeighbours(Folding):
    """
    Shows the calls that lead to a changed step and the calls just before and after each
    of them.
    """

    def shown_beside(self, *, on_path: list[bool]) -> list[bool]:
        padded = [False, *on_path, False]
        return [any(padded[index : index + 3]) for index in range(len(on_path))]
