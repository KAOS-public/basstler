"""
What several boards together ask of the person, and what stands still for another
reason.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from itertools import chain
from pathlib import Path
from typing import Self

from basstler.orchestration.inbox.board_reading import Board
from basstler.orchestration.inbox.board_rows import ItemKind
from basstler.orchestration.inbox.board_union import BoardUnion
from basstler.orchestration.inbox.matter import Matter, ShownWork, StandingWork
from basstler.orchestration.inbox.row_reading import RowProblem, RowProblemGroup
from basstler.orchestration.inbox.unasked_work import UnaskedWork
from basstler.orchestration.inbox.urgency import UrgencyRule
from basstler.orchestration.inbox.work import WorkPiece


@dataclass(frozen=True, kw_only=True)
class Inbox:
    """
    One person's inbox over several boards.
    """

    matters: tuple[Matter, ...]
    """
    What needs the person, the most urgent first.
    """

    not_understood: tuple[Matter, ...]
    """
    What may need the person, in rows of a kind the inbox does not know.
    """

    answered: tuple[Matter, ...]
    """
    What the person answered and the boards still list.
    """

    standing: tuple[StandingWork, ...]
    """
    What stands still for another reason than the person.
    """

    moving: tuple[ShownWork, ...]
    """
    The work sessions are doing.
    """

    later: tuple[WorkPiece, ...]
    """
    The work not begun that nothing above waits for.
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

    @property
    def unknown_count(self) -> int:
        """
        How many rows, or boards without any, may ask something the inbox cannot name.
        """
        return len(self.not_understood) + sum(
            problem.may_hide_a_matter for problem in self.problems
        )

    @property
    def problem_groups(self) -> tuple[RowProblemGroup, ...]:
        """
        The :attr:`problems` by their cause.
        """
        return RowProblemGroup.grouped(problems=self.problems)

    @property
    def hiding_problem_groups(self) -> tuple[RowProblemGroup, ...]:
        """
        The problems that may hide something the person is asked, by their cause.
        """
        return RowProblemGroup.grouped(
            problems=(problem for problem in self.problems if problem.may_hide_a_matter)
        )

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
        asked = (*union.asked_items(), *union.asked_holds(), *union.asked_steps())
        open_matters = tuple(matter for matter in asked if not matter.is_answered)
        unasked = UnaskedWork(union=union, matters=asked)
        return cls(
            matters=rule.ordered(
                matters=(
                    matter
                    for matter in open_matters
                    if matter.kind is not ItemKind.NOT_KNOWN
                ),
                today=today,
            ),
            not_understood=tuple(
                matter for matter in open_matters if matter.kind is ItemKind.NOT_KNOWN
            ),
            answered=tuple(matter for matter in asked if matter.is_answered),
            standing=unasked.standing,
            moving=unasked.moving,
            later=unasked.later,
            board_titles=tuple(board.heading.title for board in boards),
            problems=tuple(chain.from_iterable(board.problems for board in boards)),
            unread_files=tuple(
                chain.from_iterable(board.unread_files for board in boards)
            ),
            rule=rule,
            today=today,
        )
