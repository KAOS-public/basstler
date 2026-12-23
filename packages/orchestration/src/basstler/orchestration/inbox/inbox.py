"""
What several boards together ask of the person, and what stands still for another
reason.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from itertools import chain
from pathlib import Path
from typing import Self

from basstler.orchestration.inbox.board_reading import Board, PlacedStep
from basstler.orchestration.inbox.board_rows import BoardItem, ItemKind, StepStatus
from basstler.orchestration.inbox.matter import (
    Asked,
    Matter,
    MatterRow,
    NextToAct,
    StandingWork,
)
from basstler.orchestration.inbox.row_reading import BoardRow, RowProblem
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler.orchestration.inbox.work import WorkOrder, WorkPiece

# %% the boards read as one


@dataclass(frozen=True, kw_only=True)
class BoardUnion:
    """
    Several boards read as one: rows that mean the same are taken together.
    """

    boards: tuple[Board, ...]
    """
    The boards.
    """

    @cached_property
    def work_order(self) -> WorkOrder:
        """
        What waits for what, across the boards.
        """
        return WorkOrder.from_boards(boards=self.boards)

    @cached_property
    def items(self) -> tuple[BoardRow[BoardItem], ...]:
        """
        Every item, each board's in the order the board gives them.
        """
        return tuple(
            row
            for board in self.boards
            for row in sorted(board.items, key=lambda row: row.content.order)
        )

    @cached_property
    def steps_with_an_item(self) -> frozenset[PlacedStep]:
        """
        The map steps an item stands for too.
        """
        return frozenset(
            step for row in self.items for step in self.work_order.steps_of(row=row)
        )

    @cached_property
    def answered_places(self) -> frozenset[tuple[str, str]]:
        """
        The board and name of every row the person answered.
        """
        return frozenset(
            (board.heading.name, name)
            for board in self.boards
            for name in board.answered_items
        )

    # %% what needs the person

    @staticmethod
    def shared_names(*, row: BoardRow[BoardItem]) -> frozenset[tuple[str, ...]]:
        """
        :param row: An item that needs the person.
        :return: What another row of the same matter may share with it: the reviewed
            page, or a question's page and words, and the name its board gave it.
        """
        content = row.content
        address = WorkPiece.from_item(row=row).address
        is_review = content.kind is ItemKind.REVIEW
        names = {(content.kind, address, *(() if is_review else (content.title,)))}
        if content.matter is not None:
            names.add((content.matter,))
        return frozenset(names)

    def asked_items(self) -> tuple[Matter, ...]:
        """
        :return: What the boards' items ask of the person, each matter once.
        """
        rows_by_names: dict[frozenset[tuple[str, ...]], list[BoardRow[BoardItem]]] = {}
        for row in self.items:
            if not row.content.kind.needs_the_person:
                continue
            names = self.shared_names(row=row)
            rows: list[BoardRow[BoardItem]] = []
            for same_matter in [group for group in rows_by_names if group & names]:
                names |= same_matter
                rows += rows_by_names.pop(same_matter)
            rows_by_names[names] = [*rows, row]
        return tuple(self.matter(rows=rows) for rows in rows_by_names.values())

    def matter(self, *, rows: list[BoardRow[BoardItem]]) -> Matter:
        """
        :param rows: Every row of one matter.
        :return: The matter as the row asked first tells it, completed by the others.
        """
        first = min(rows, key=self.latest_day_asked)
        lines = (row.content.lines for row in rows if row.content.lines is not None)
        options = (row.content.options for row in rows if row.content.options)
        steps = {step for row in rows for step in self.work_order.steps_of(row=row)}
        held = self.work_order.held_behind(steps=tuple(steps))
        if held is not None and first.content.kind is ItemKind.REVIEW:
            held |= {WorkPiece.from_item(row=first)}
        return Matter(
            title=first.content.title,
            kind=first.content.kind,
            note=first.content.note or "",
            url=first.content.url,
            options=first.content.options or next(options, ()),
            rows=tuple(
                MatterRow(
                    board_title=row.board.title,
                    board_url=row.board.url,
                    identifier=row.identifier,
                    is_answered=(row.board.name, row.identifier)
                    in self.answered_places,
                )
                for row in rows
            ),
            asked=Asked.from_row(row=first),
            changed_lines=next(lines, None),
            trial_minutes=max(row.content.minutes for row in rows),
            held=held,
        )

    @staticmethod
    def latest_day_asked(row: BoardRow[BoardItem]) -> date:
        """
        :param row: An item.
        :return: The day it was asked at the latest, the last of all days without one.
        """
        asked = Asked.from_row(row=row)
        return date.max if asked is None else asked.day

    def asked_steps(self) -> tuple[Matter, ...]:
        """
        :return: The steps only a map gives to the person, and nothing else holds up.
        """
        return tuple(
            Matter(
                title=placed.step.title,
                note=placed.step.note or "",
                url=placed.step.url,
                rows=(
                    MatterRow(
                        board_title=placed.board.title,
                        board_url=placed.board.url,
                        identifier=placed.step.identifier,
                        is_answered=(placed.board.name, placed.step.identifier)
                        in self.answered_places,
                    ),
                ),
                held=self.work_order.held_behind(steps=(placed,)),
            )
            for placed in self.work_order.ready_steps(status=StepStatus.YOU)
            if placed not in self.steps_with_an_item
        )

    # %% what does not need the person

    def works_of_kind(
        self, *, kind: ItemKind
    ) -> dict[WorkPiece, list[BoardRow[BoardItem]]]:
        """
        :param kind: A kind of item.
        :return: The rows of that kind, by the piece of work they are about.
        """
        rows_by_work = defaultdict(list)
        for row in self.items:
            if row.content.kind is kind:
                rows_by_work[WorkPiece.from_item(row=row)].append(row)
        return rows_by_work

    def standing_items(self) -> dict[WorkPiece, StandingWork]:
        """
        :return: The work the boards' items call on hold.
        """
        return {
            piece: StandingWork(
                title=piece.title,
                next_to_act=NextToAct.from_rows(rows=tuple(rows)),
                board_titles=tuple(dict.fromkeys(row.board.title for row in rows)),
                note=next((row.content.note for row in rows if row.content.note), ""),
                url=rows[0].content.url,
                held=self.work_order.held_behind(
                    steps=tuple(
                        {
                            step
                            for row in rows
                            for step in self.work_order.steps_of(row=row)
                        }
                    )
                ),
            )
            for piece, rows in self.works_of_kind(kind=ItemKind.HOLD).items()
        }

    def standing_steps(self) -> dict[WorkPiece, StandingWork]:
        """
        :return: The work only a map says is waiting, with nothing left to do before it.
        """
        return {
            WorkPiece.from_step(placed=placed): StandingWork(
                title=placed.step.title,
                next_to_act=NextToAct.NOT_KNOWN,
                board_titles=(placed.board.title,),
                note=placed.step.note or "",
                url=placed.step.url,
                held=self.work_order.held_behind(steps=(placed,)),
            )
            for placed in self.work_order.ready_steps(status=StepStatus.WAITING)
            if placed not in self.steps_with_an_item
        }

    def standing(self, *, matters: tuple[Matter, ...]) -> tuple[StandingWork, ...]:
        """
        :param matters: What the person is asked.
        :return: The work that stands still for another reason than one of these.
        """
        addresses = {
            WorkPiece.same_page(url=matter.url) for matter in matters if matter.url
        }
        addresses |= {
            piece.address for matter in matters for piece in matter.held or ()
        }
        works = self.standing_steps() | self.standing_items()
        return tuple(
            work for piece, work in works.items() if piece.address not in addresses
        )


# %% the inbox


@dataclass(frozen=True, kw_only=True)
class Inbox:
    """
    One person's inbox over several boards.
    """

    matters: tuple[Matter, ...]
    """
    What needs the person, the most urgent first.
    """

    answered: tuple[Matter, ...]
    """
    What the person answered and the boards still hold.
    """

    standing: tuple[StandingWork, ...]
    """
    What stands still for another reason than the person.
    """

    moving: tuple[WorkPiece, ...]
    """
    The work sessions are doing.
    """

    queued: tuple[WorkPiece, ...]
    """
    The work not started yet.
    """

    board_titles: tuple[str, ...]
    """
    The boards read.
    """

    problems: tuple[RowProblem, ...]
    """
    The rows that could not be used, or not in full.
    """

    unread_files: tuple[Path, ...]
    """
    The files that hold no collection the inbox reads.
    """

    rule: UrgencyRule
    """
    The rule the matters are ordered by.
    """

    today: date
    """
    The day the inbox was made on.
    """

    @classmethod
    def from_boards(
        cls, *, boards: tuple[Board, ...], rule: UrgencyRule, today: date
    ) -> Self:
        """
        :param boards: The person's boards.
        :param rule: The rule to order by.
        :param today: The day the inbox is made on.
        """
        union = BoardUnion(boards=boards)
        asked = (*union.asked_items(), *union.asked_steps())
        open_matters = tuple(matter for matter in asked if not matter.is_answered)
        return cls(
            matters=rule.ordered(matters=open_matters, today=today),
            answered=tuple(matter for matter in asked if matter.is_answered),
            standing=union.standing(matters=open_matters),
            moving=tuple(union.works_of_kind(kind=ItemKind.RUNNING)),
            queued=tuple(union.works_of_kind(kind=ItemKind.QUEUE)),
            board_titles=tuple(board.heading.title for board in boards),
            problems=tuple(chain.from_iterable(board.problems for board in boards)),
            unread_files=tuple(
                chain.from_iterable(board.unread_files for board in boards)
            ),
            rule=rule,
            today=today,
        )
