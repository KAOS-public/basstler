"""
Which pieces of work wait for which, across the maps of every board.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Self
from urllib.parse import urlsplit

from basstler.orchestration.inbox.board_reading import Board, PlacedStep
from basstler.orchestration.inbox.board_rows import BoardItem, StepStatus
from basstler.orchestration.inbox.row_reading import BoardRow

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

    @staticmethod
    def same_page(*, url: str) -> str:
        """
        >>> WorkPiece.same_page(url="https://github.com/octocat/hello/pull/1/#top")
        'github.com/octocat/hello/pull/1'

        :param url: A web address.
        :return: What every spelling of the address of one page shares.
        """
        parts = urlsplit(url)
        return f"{parts.netloc}{parts.path}".rstrip("/")

    @classmethod
    def from_step(cls, *, placed: PlacedStep) -> Self:
        """
        :param placed: A map's step.
        :return: The work the step is.
        """
        step = placed.step
        place = f"{placed.place}/{step.identifier}"
        return cls(
            address=cls.same_page(url=step.url) if step.url else place, title=step.title
        )

    @classmethod
    def from_item(cls, *, row: BoardRow[BoardItem]) -> Self:
        """
        :param row: A board's item.
        :return: The work the item is about.
        """
        url = row.content.url
        place = f"{row.board.name}/{row.identifier}"
        return cls(
            address=cls.same_page(url=url) if url else place, title=row.content.title
        )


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
    def steps_by_place(self) -> dict[tuple[str, str], list[PlacedStep]]:
        """
        The steps by the board they are on and the name they have there.
        """
        steps = defaultdict(list)
        for placed in self.steps:
            steps[placed.board.name, placed.step.identifier].append(placed)
        return steps

    def steps_of(self, *, row: BoardRow[BoardItem]) -> tuple[PlacedStep, ...]:
        """
        :param row: A board's item.
        :return: The steps standing for it: those named like it on its board, else every
            step about its page.
        """
        named = self.steps_by_place.get((row.board.name, row.identifier))
        address = WorkPiece.from_item(row=row).address
        return tuple(named or self.steps_by_work.get(address, ()))

    def followers(self, *, placed: PlacedStep) -> tuple[PlacedStep, ...]:
        """
        :param placed: A step.
        :return: The steps of its map that come right after it and wait for it.
        """
        return tuple(
            other
            for other in self.steps
            if other.place == placed.place
            and placed.step.identifier in other.step.after
            and other.step.status.is_held_by_what_comes_before
        )

    def elsewhere(self, *, placed: PlacedStep) -> tuple[PlacedStep, ...]:
        """
        :param placed: A step.
        :return: The unfinished steps of other maps standing for the same work.
        """
        return tuple(
            other
            for other in self.steps_by_work[WorkPiece.from_step(placed=placed).address]
            if other.place != placed.place
            and other.step.status.is_held_by_what_comes_before
        )

    def held_behind(
        self, *, steps: tuple[PlacedStep, ...]
    ) -> frozenset[WorkPiece] | None:
        """
        :param steps: The steps of one matter.
        :return: Every piece of work that cannot go on before them, through any number of
            others; ``None`` when no map of theirs says what comes after what.
        """
        places = {placed.place for placed in steps}
        if not any(
            placed.step.after for placed in self.steps if placed.place in places
        ):
            return None
        held: set[WorkPiece] = set()
        reached: set[PlacedStep] = set(steps)
        open_steps = list(steps)
        while open_steps:
            for follower in self.followers(placed=open_steps.pop()):
                held.add(WorkPiece.from_step(placed=follower))
                new_steps = {follower, *self.elsewhere(placed=follower)} - reached
                reached |= new_steps
                open_steps.extend(new_steps)
        return frozenset(held)

    def ready_steps(self, *, status: StepStatus) -> tuple[PlacedStep, ...]:
        """
        :param status: Where the steps stand.
        :return: The steps standing there before which nothing is left to do.
        """
        unfinished = {
            (placed.place, placed.step.identifier)
            for placed in self.steps
            if placed.step.status not in (StepStatus.DONE, StepStatus.DROPPED)
        }
        return tuple(
            placed
            for placed in self.steps
            if placed.step.status is status
            and not any(
                (placed.place, name) in unfinished for name in placed.step.after
            )
        )
