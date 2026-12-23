"""
Several boards read as one.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property

from basstler.orchestration.inbox.board_reading import Board, PlacedStep
from basstler.orchestration.inbox.board_rows import (
    AnswerOption,
    BoardAnswer,
    BoardItem,
    BoardLink,
    ItemKind,
    StepStatus,
)
from basstler.orchestration.inbox.matter import (
    Asked,
    Matter,
    MatterRow,
)
from basstler.orchestration.inbox.row_reading import BoardHeading, BoardRow
from basstler.orchestration.inbox.web_page import WebPage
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
    def answers(self) -> dict[tuple[BoardHeading, str], BoardAnswer]:
        """
        The person's answers, by the board and the name of the row they answer.
        """
        return {
            (answer.board, answer.identifier): answer.content
            for board in self.boards
            for answer in board.answers
        }

    @cached_property
    def unfinished_items(self) -> tuple[BoardRow[BoardItem], ...]:
        """
        Every item that is not done.
        """
        return tuple(row for row in self.items if row.content.kind is not ItemKind.DONE)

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
        :return: What the boards' items ask, or may ask, of the person, each matter once.
        """
        rows_by_names: dict[frozenset[tuple[str, ...]], list[BoardRow[BoardItem]]] = {}
        for row in self.items:
            if not row.content.kind.may_need_the_person:
                continue
            names = self.shared_names(row=row)
            rows: list[BoardRow[BoardItem]] = []
            for same_matter in [group for group in rows_by_names if group & names]:
                names |= same_matter
                rows += rows_by_names.pop(same_matter)
            rows_by_names[names] = [*rows, row]
        return tuple(self.matter(rows=rows) for rows in rows_by_names.values())

    def steps_of(self, *, rows: Iterable[BoardRow[BoardItem]]) -> frozenset[PlacedStep]:
        """
        :param rows: Some items.
        :return: The map steps standing for them.
        """
        return frozenset(
            step for row in rows for step in self.work_order.steps_of(row=row)
        )

    def steps_of_work(
        self, *, rows: Iterable[BoardRow[BoardItem]]
    ) -> frozenset[PlacedStep]:
        """
        :param rows: The items of one piece of work.
        :return: The map steps standing for them on any board, without those that wait
            for them and those of another matter about the same page.
        """
        rows = tuple(rows)
        steps = self.steps_of(rows=rows)
        behind = self.work_order.held_behind(steps=steps)
        others = self.steps_of_other_matters(rows=rows)
        return steps | (self.work_order.same_work(steps=steps) - behind - others)

    def steps_of_other_matters(
        self, *, rows: tuple[BoardRow[BoardItem], ...]
    ) -> frozenset[PlacedStep]:
        """
        :param rows: The items of one piece of work.
        :return: The steps standing for what else the person is asked: a question's own,
            and every step about the page of a review.
        """
        others = [
            row
            for row in self.items
            if row not in rows and row.content.kind.may_need_the_person
        ]
        questions = (row for row in others if row.content.kind is not ItemKind.REVIEW)
        reviews = (row for row in others if row.content.kind is ItemKind.REVIEW)
        return self.steps_of(rows=questions) | self.work_order.same_work(
            steps=self.steps_of(rows=reviews)
        )

    def held_behind(
        self, *, steps: frozenset[PlacedStep]
    ) -> frozenset[WorkPiece] | None:
        """
        :param steps: The steps of one matter or piece of work.
        :return: The work that waits for them, ``None`` when no map says.
        """
        held = self.work_order.held_behind(steps=steps)
        if not held and not self.work_order.is_ordered(steps=steps):
            return None
        pieces = (WorkPiece.from_step(placed=placed) for placed in held)
        return frozenset(
            replace(piece, note=self.note_of(rows=self.held_rows.get(piece, ())))
            for piece in pieces
        )

    @staticmethod
    def note_of(*, rows: Iterable[BoardRow[BoardItem]]) -> str:
        """
        :param rows: The rows of one matter or piece of work.
        :return: The first note among them, empty when none has one.
        """
        return next((row.content.note for row in rows if row.content.note), "")

    @staticmethod
    def links_of(*, rows: Iterable[BoardRow[BoardItem]]) -> tuple[BoardLink, ...]:
        """
        :param rows: The rows of one matter or piece of work.
        :return: The pages they link to besides their own, each once.
        """
        own_pages = {WorkPiece.from_item(row=row).address for row in rows}
        links = {
            WebPage(url=link.url).address: link
            for row in rows
            for link in row.content.links
        }
        return tuple(
            link for address, link in links.items() if address not in own_pages
        )

    def matter(self, *, rows: list[BoardRow[BoardItem]]) -> Matter:
        """
        :param rows: Every row of one matter.
        :return: The matter as the row asked first tells it, completed by the others.
        """
        rows = sorted(rows, key=self.latest_day_asked)
        first = rows[0]
        lines = (row.content.lines for row in rows if row.content.lines is not None)
        is_review = first.content.kind is ItemKind.REVIEW
        steps = self.steps_of_work(rows=rows)
        held = self.held_behind(steps=steps)
        if held is not None and is_review:
            held |= {WorkPiece.from_item(row=first)}
        return Matter(
            title=first.content.title,
            kind=first.content.kind,
            note=self.note_of(rows=rows),
            url=first.content.url,
            rows=tuple(
                MatterRow(
                    board=row.board,
                    identifier=row.identifier,
                    title=row.content.title,
                    note=row.content.note or "",
                    options=row.content.options,
                    answer=self.answer_to(
                        board=row.board,
                        identifier=row.identifier,
                        options=row.content.options,
                    ),
                )
                for row in rows
            ),
            asked=Asked.from_row(row=first),
            changed_lines=next(lines, None),
            trial_minutes=max(row.content.minutes for row in rows),
            links=self.links_of(rows=rows),
            held=held,
            steps=steps,
        )

    def answer_to(
        self,
        *,
        board: BoardHeading,
        identifier: str,
        options: tuple[AnswerOption, ...] = (),
    ) -> str:
        """
        :param board: A board.
        :param identifier: The name of a row or step on it.
        :param options: The answers it offers.
        :return: The person's answer in words, empty without one.
        """
        answer = self.answers.get((board, identifier), BoardAnswer())
        return answer.in_words(options=options)

    @staticmethod
    def latest_day_asked(row: BoardRow[BoardItem]) -> date:
        """
        :param row: An item.
        :return: The day it was asked at the latest, the last of all days without one.
        """
        asked = Asked.from_row(row=row)
        return date.max if asked is None else asked.day

    @cached_property
    def steps_for_the_person(self) -> frozenset[PlacedStep]:
        """
        The steps a map gives to the person and no step before them holds up.
        """
        return frozenset(
            placed
            for placed in self.work_order.steps
            if placed.step.status is StepStatus.YOU
            and not self.work_order.predecessors[placed]
        )

    def asked_holds(self) -> tuple[Matter, ...]:
        """
        :return: The work on hold that a map gives to the person, without what another
            item says of the same step.
        """
        steps_told_of = self.steps_of(
            rows=(
                row
                for row in self.unfinished_items
                if row.content.kind is not ItemKind.HOLD
            )
        )
        return tuple(
            self.matter(rows=rows)
            for rows in self.held_rows.values()
            if self.steps_of(rows=rows) & (self.steps_for_the_person - steps_told_of)
        )

    def asked_steps(self) -> tuple[Matter, ...]:
        """
        :return: The steps only a map gives to the person, and no item is about.
        """
        steps_with_an_item = self.steps_of(rows=self.unfinished_items)
        return tuple(
            Matter(
                title=placed.step.title,
                note=placed.step.note or "",
                url=placed.step.url,
                rows=(
                    MatterRow(
                        board=placed.board,
                        identifier=placed.step.identifier,
                        title=placed.step.title,
                        answer=self.answer_to(
                            board=placed.board, identifier=placed.step.identifier
                        ),
                    ),
                ),
                held=self.held_behind(steps=frozenset({placed})),
                steps=frozenset({placed}),
            )
            for placed in self.work_order.steps
            if placed in self.steps_for_the_person and placed not in steps_with_an_item
        )

    # %% what does not need the person

    @cached_property
    def held_rows(self) -> dict[WorkPiece, list[BoardRow[BoardItem]]]:
        """
        The items on hold, by the piece of work they are about.
        """
        return self.works_of_kind(kind=ItemKind.HOLD)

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
