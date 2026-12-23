"""
The work that does not wait for an answer: stuck, moving, or only later.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.orchestration.inbox.board_reading import PlacedStep
from basstler.orchestration.inbox.board_rows import BoardItem, ItemKind, StepStatus
from basstler.orchestration.inbox.board_union import BoardUnion
from basstler.orchestration.inbox.matter import (
    Matter,
    NextToAct,
    ShownWork,
    StandingWork,
)
from basstler.orchestration.inbox.row_reading import BoardRow
from basstler.orchestration.inbox.work import WorkPiece


@dataclass(frozen=True, kw_only=True)
class UnaskedWork:
    """
    What the boards hold besides the matters of the person, each piece in one place.
    """

    union: BoardUnion
    """
    The boards.
    """

    matters: tuple[Matter, ...]
    """
    What the person was asked, answered or not.
    """

    # %% moving

    @cached_property
    def running_rows(self) -> dict[WorkPiece, list[BoardRow[BoardItem]]]:
        """
        The items a session is doing, by their work.
        """
        return self.union.works_of_kind(kind=ItemKind.RUNNING)

    @cached_property
    def moving(self) -> tuple[ShownWork, ...]:
        """
        The work sessions are doing: as items say, and as maps say of steps without one.
        """
        steps_with_an_item = self.union.steps_of(rows=self.union.items)
        running_steps = {
            WorkPiece.from_step(placed=placed): placed
            for placed in self.union.work_order.steps
            if placed.step.status is StepStatus.RUNNING
            and placed not in steps_with_an_item
        }
        return (
            *(
                ShownWork(
                    title=piece.title,
                    note=self.union.note_of(rows=rows),
                    url=rows[0].content.url,
                    links=self.union.links_of(rows=rows),
                    steps=self.union.steps_of_work(rows=rows),
                    held=self.union.held_behind(
                        steps=self.union.steps_of_work(rows=rows)
                    ),
                )
                for piece, rows in self.running_rows.items()
            ),
            *(
                ShownWork(
                    title=placed.step.title,
                    note=placed.step.note or "",
                    url=placed.step.url,
                    steps=frozenset({placed}),
                    held=self.union.held_behind(steps=frozenset({placed})),
                )
                for piece, placed in running_steps.items()
                if piece not in self.running_rows
            ),
        )

    # %% stuck

    @cached_property
    def hold_rows(self) -> dict[WorkPiece, list[BoardRow[BoardItem]]]:
        """
        The items on hold, by their work.
        """
        return self.union.works_of_kind(kind=ItemKind.HOLD)

    @cached_property
    def accounted_steps(self) -> frozenset[PlacedStep]:
        """
        The steps of what the person was asked and of what moves.
        """
        works = (*self.matters, *self.moving)
        return frozenset(step for work in works for step in work.steps)

    @cached_property
    def accounted_pieces(self) -> frozenset[WorkPiece]:
        """
        The work the person was asked about, and what moves.
        """
        return frozenset(work.piece for work in (*self.matters, *self.moving))

    @cached_property
    def standing(self) -> tuple[StandingWork, ...]:
        """
        The work nobody moves at which the waits of everything on hold end.

        A wait that ends at a matter or at moving work is counted there instead.
        """
        held_steps = self.union.steps_of_work(
            rows=(row for rows in self.hold_rows.values() for row in rows)
        )
        stuck: dict[WorkPiece, StandingWork] = {}
        for piece, rows in self.hold_rows.items():
            steps = self.union.steps_of_work(rows=rows)
            if piece in self.accounted_pieces or steps & self.accounted_steps:
                continue
            ends = self.union.work_order.ends(steps=steps, known=self.accounted_steps)
            if not ends:
                stuck[piece] = self.hold(rows=rows)
            for end in ends - self.accounted_steps - held_steps:
                stuck[WorkPiece.from_step(placed=end)] = self.not_begun(placed=end)
        return tuple(stuck.values())

    def hold(self, *, rows: list[BoardRow[BoardItem]]) -> StandingWork:
        """
        :param rows: The rows of one piece of work on hold.
        :return: The work, with what waits behind it.
        """
        steps = self.union.steps_of_work(rows=rows)
        return StandingWork(
            title=rows[0].content.title,
            note=self.union.note_of(rows=rows),
            url=rows[0].content.url,
            links=self.union.links_of(rows=rows),
            next_to_act=NextToAct.from_rows(rows=tuple(rows)),
            board_titles=tuple(dict.fromkeys(row.board.title for row in rows)),
            steps=steps,
            held=self.union.held_behind(steps=steps),
        )

    def not_begun(self, *, placed: PlacedStep) -> StandingWork:
        """
        :param placed: A step held work waits for, itself waiting for nothing.
        :return: The step's work, with what waits behind it.
        """
        return StandingWork(
            title=placed.step.title,
            note=placed.step.note or "",
            url=placed.step.url,
            next_to_act=NextToAct.NOT_BEGUN,
            board_titles=(placed.board.title,),
            steps=frozenset({placed}),
            held=self.union.held_behind(steps=frozenset({placed})),
        )

    # %% later

    @cached_property
    def later(self) -> tuple[WorkPiece, ...]:
        """
        Everything unfinished that is neither asked, moving, stuck nor behind one of
        these.
        """
        order = self.union.work_order
        works = (*self.matters, *self.moving, *self.standing)
        steps = frozenset(step for work in works for step in work.steps)
        placed_elsewhere = steps | order.held_behind(steps=steps)
        pieces = {work.piece for work in works} | {
            WorkPiece.from_step(placed=placed) for placed in placed_elsewhere
        }
        rows = tuple(
            row
            for kind in (ItemKind.QUEUE, ItemKind.HOLD)
            for piece, rows in self.union.works_of_kind(kind=kind).items()
            for row in rows
            if piece not in pieces
            and not self.union.steps_of(rows=(row,)) & placed_elsewhere
        )
        steps_with_an_item = self.union.steps_of(rows=self.union.items)
        return tuple(
            dict.fromkeys(
                (
                    *(WorkPiece.from_item(row=row) for row in rows),
                    *(
                        WorkPiece.from_step(placed=placed)
                        for placed in order.steps
                        if not placed.step.status.is_finished
                        and placed not in placed_elsewhere
                        and placed not in steps_with_an_item
                        and WorkPiece.from_step(placed=placed) not in pieces
                    ),
                )
            )
        )
