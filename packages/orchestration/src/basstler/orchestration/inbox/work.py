"""
Which pieces of work wait for which, across the maps of every board.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Self

from basstler.orchestration.inbox.board_reading import Board, PlacedStep
from basstler.orchestration.inbox.board_rows import BoardItem
from basstler.orchestration.inbox.row_reading import BoardRow
from basstler.orchestration.inbox.web_page import WebPage

# %% one piece of work


@dataclass(frozen=True, kw_only=True)
class WorkPiece:
    """
    A piece of work, the same one wherever a board names it.
    """

    address: str
    """
    What tells the piece apart: its web address, else its place on its board.
    """

    title: str = field(compare=False)
    """
    The piece in one line.
    """

    number: str = field(default="", compare=False)
    """
    The number of its pull request or issue, empty without one.
    """

    note: str = field(default="", compare=False)
    """
    Why it is on hold, empty when no board says.
    """

    @classmethod
    def from_page(cls, *, url: str | None, place: str, title: str) -> Self:
        """
        :param url: The address of the piece's page.
        :param place: Where a board names the piece, which tells it apart without a page.
        :param title: The piece in one line.
        """
        page = WebPage(url=url or "")
        if not page.is_absolute:
            return cls(address=place, title=title)
        return cls(address=page.address, title=title, number=page.number)

    @classmethod
    def from_step(cls, *, placed: PlacedStep) -> Self:
        """
        :param placed: A map's step.
        :return: The work the step is.
        """
        step = placed.step
        place = f"{placed.place}/{step.identifier}"
        return cls.from_page(url=step.url, place=place, title=step.title)

    @classmethod
    def from_item(cls, *, row: BoardRow[BoardItem]) -> Self:
        """
        :param row: A board's item.
        :return: The work the item is about.
        """
        place = f"{row.board.name}/{row.identifier}"
        return cls.from_page(url=row.content.url, place=place, title=row.content.title)


# %% what waits for what


@dataclass(frozen=True, kw_only=True)
class WorkOrder:
    """
    The steps of every board's maps, and what each comes after.
    """

    steps: tuple[PlacedStep, ...]
    """
    Every step of every map.
    """

    @classmethod
    def from_boards(cls, *, boards: Iterable[Board]) -> Self:
        """
        :param boards: The boards whose maps say what comes after what.
        """
        return cls(steps=tuple(step for board in boards for step in board.steps))

    @cached_property
    def steps_by_work(self) -> dict[str, list[PlacedStep]]:
        """
        The steps of one piece of work on every map, by the piece's address.
        """
        steps = defaultdict(list)
        for placed in self.steps:
            steps[WorkPiece.from_step(placed=placed).address].append(placed)
        return steps

    @cached_property
    def steps_by_name(self) -> dict[tuple[str, str], list[PlacedStep]]:
        """
        The steps by the board they are on and the name they have there.
        """
        steps = defaultdict(list)
        for placed in self.steps:
            steps[placed.board.name, placed.step.identifier].append(placed)
        return steps

    @cached_property
    def predecessors(self) -> dict[PlacedStep, tuple[PlacedStep, ...]]:
        """
        The unfinished steps each step comes right after.
        """
        return {
            placed: tuple(
                before
                for name in placed.step.after
                for before in self.steps_named(name=name, near=placed)
                if not before.step.status.is_finished
            )
            for placed in self.steps
        }

    @cached_property
    def followers(self) -> dict[PlacedStep, list[PlacedStep]]:
        """
        The steps that come right after each unfinished step and wait for it.
        """
        followers = defaultdict(list)
        for placed, predecessors in self.predecessors.items():
            if placed.step.status.is_held_by_what_comes_before:
                for before in predecessors:
                    followers[before].append(placed)
        return followers

    def steps_named(self, *, name: str, near: PlacedStep) -> list[PlacedStep]:
        """
        :param name: A step's name.
        :param near: A step of the same board.
        :return: The steps of that name on the same map, else on the board's other maps.
        """
        named = self.steps_by_name.get((near.board.name, name), [])
        return [step for step in named if step.place == near.place] or named

    def steps_of(self, *, row: BoardRow[BoardItem]) -> tuple[PlacedStep, ...]:
        """
        :param row: A board's item.
        :return: The steps standing for it: those named like it on its board, else every
            step about its page.
        """
        named = self.steps_by_name.get((row.board.name, row.identifier))
        address = WorkPiece.from_item(row=row).address
        return tuple(named or self.steps_by_work.get(address, ()))

    def same_work(self, *, steps: Iterable[PlacedStep]) -> frozenset[PlacedStep]:
        """
        :param steps: Some steps.
        :return: Them and the unfinished steps of any map standing for the same work.
        """
        return frozenset(steps) | {
            other
            for placed in steps
            for other in self.steps_by_work[WorkPiece.from_step(placed=placed).address]
            if not other.step.status.is_finished
        }

    def held_behind(self, *, steps: Iterable[PlacedStep]) -> frozenset[PlacedStep]:
        """
        :param steps: The steps of one matter or piece of work.
        :return: Every other step that waits for them, through any number of others.
        """
        start = frozenset(steps)
        reached = set(start)
        open_steps = list(start)
        while open_steps:
            followers = self.followers.get(open_steps.pop(), ())
            waiting = {
                step
                for step in self.same_work(steps=followers)
                if step.step.status.is_held_by_what_comes_before
            }
            open_steps.extend(waiting - reached)
            reached |= waiting
        return frozenset(reached - start)

    def is_ordered(self, *, steps: Iterable[PlacedStep]) -> bool:
        """
        :param steps: Some steps.
        :return: Whether a map of theirs says what comes after what.
        """
        places = {placed.place for placed in steps}
        return any(placed.step.after for placed in self.steps if placed.place in places)

    def before(self, *, steps: Iterable[PlacedStep]) -> frozenset[PlacedStep]:
        """
        :param steps: Some steps.
        :return: The unfinished steps they come right after.
        """
        return frozenset(
            before for placed in steps for before in self.predecessors[placed]
        )

    def ends(
        self, *, steps: Iterable[PlacedStep], known: frozenset[PlacedStep]
    ) -> frozenset[PlacedStep]:
        """
        Follow what some steps wait for to where each wait ends.

        :param steps: The steps that wait.
        :param known: Steps no wait is followed beyond.
        :return: The ends: a known step, or one that waits for no other; none when the
            steps themselves wait for nothing.
        """
        start = self.same_work(steps=steps)
        reached = set(start)
        open_works = [start]
        ends: set[PlacedStep] = set()
        while open_works:
            for before in self.before(steps=open_works.pop()) - reached:
                work = self.same_work(steps=(before,))
                reached |= work
                if work & known:
                    ends |= work & known
                elif self.before(steps=work):
                    open_works.append(work)
                else:
                    ends.add(before)
        return frozenset(ends)
