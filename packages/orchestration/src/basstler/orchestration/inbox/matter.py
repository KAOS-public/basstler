"""
What needs the person, and what stands still for another reason, each once however many
boards hold it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Self

from basstler.orchestration.inbox.board_reading import PlacedStep
from basstler.orchestration.inbox.board_rows import (
    AnswerOption,
    BoardItem,
    BoardLink,
    ItemKind,
)
from basstler.orchestration.inbox.row_reading import BoardHeading, BoardRow
from basstler.orchestration.inbox.work import WorkPiece

# %% what every shown thing has


@dataclass(frozen=True, kw_only=True)
class ShownWork:
    """
    A question or a piece of work as the inbox shows it, with what waits behind it.
    """

    title: str
    """
    The work in one line.
    """

    note: str = ""
    """
    What there is to know of it.
    """

    url: str | None = None
    """
    The page it is about.
    """

    links: tuple[BoardLink, ...] = ()
    """
    Further pages to read about it.
    """

    held: frozenset[WorkPiece] | None = None
    """
    The work that cannot go on before it, a reviewed pull request itself included;
    ``None`` when no map says.
    """

    steps: frozenset[PlacedStep] = frozenset()
    """
    The map steps standing for it.
    """

    @property
    def piece(self) -> WorkPiece:
        """
        The work it is, told apart by its page, else by its title.
        """
        return WorkPiece.from_page(url=self.url, place=self.title, title=self.title)

    @property
    def page_number(self) -> str:
        """
        The number of the pull request or issue it is about, empty for another page.
        """
        return self.piece.number


# %% since when a matter waits


@dataclass(frozen=True, kw_only=True)
class Asked:
    """
    The day a matter first waited for the person.
    """

    day: date
    """
    The day.
    """

    is_known: bool = True
    """
    Whether a board gives the day; otherwise the matter was asked on it at the latest.
    """

    @classmethod
    def from_row(cls, *, row: BoardRow[BoardItem]) -> Self | None:
        """
        :param row: A board's item.
        :return: When it was asked, by its last change where the board does not say;
            ``None`` when the row holds no date at all.
        """
        if row.content.asked is not None:
            return cls(day=row.content.asked.date())
        if row.updated_at is not None:
            return cls(day=row.updated_at.date(), is_known=False)
        return None

    def days_until(self, *, today: date) -> int:
        """
        :param today: The day to count to.
        :return: The days the matter waited, none for one asked later.
        """
        return max(0, (today - self.day).days)


# %% what needs the person


@dataclass(frozen=True, kw_only=True)
class MatterRow:
    """
    One board's row of a matter.
    """

    board: BoardHeading
    """
    The board.
    """

    identifier: str
    """
    The row's name on the board.
    """

    title: str
    """
    The matter in one line, as the board tells it.
    """

    note: str = ""
    """
    What the board says there is to know of it.
    """

    options: tuple[AnswerOption, ...] = ()
    """
    The answers the board offers.
    """

    answer: str = ""
    """
    The person's answer the board holds, empty while it waits for one.
    """

    @property
    def recommendation(self) -> frozenset[str]:
        """
        The answers the board recommends, all it offers when it recommends none.
        """
        recommended = (option.text for option in self.options if option.recommended)
        return frozenset(recommended) or frozenset(
            option.text for option in self.options
        )


@dataclass(frozen=True, kw_only=True)
class AnswerOffer:
    """
    The answers offered by the boards that recommend the same one.
    """

    rows: tuple[MatterRow, ...]
    """
    The boards' rows, which one answer is given to.
    """

    @property
    def options(self) -> tuple[AnswerOption, ...]:
        """
        The answers, as the first board that offers any words them.
        """
        return next((row.options for row in self.rows if row.options), ())

    @property
    def note(self) -> str:
        """
        What the first board that says anything says there is to know.
        """
        return next((row.note for row in self.rows if row.note), "")


@dataclass(frozen=True, kw_only=True)
class Matter(ShownWork):
    """
    One question or review that needs the person.
    """

    kind: ItemKind | None = None
    """
    What is asked, ``None`` when only a map says that the person's turn has come.
    """

    rows: tuple[MatterRow, ...] = ()
    """
    The matter's row on each board that holds it, the one asked first in front.
    """

    asked: Asked | None = None
    """
    Since when it waits, ``None`` when no board says.
    """

    changed_lines: int | None = None
    """
    How many lines a pull request changes, ``None`` when no board says.
    """

    trial_minutes: float = 0
    """
    How many minutes trying something out takes before answering.
    """

    @property
    def is_answered(self) -> bool:
        """
        Whether every board holds the person's answer.
        """
        return all(row.answer for row in self.rows)

    @property
    def offers(self) -> tuple[AnswerOffer, ...]:
        """
        What each group of boards still waiting for an answer offers; boards that
        recommend differently are never in one group.
        """
        rows_by_recommendation: dict[frozenset[str], list[MatterRow]] = {}
        silent_rows: list[MatterRow] = []
        for row in self.rows:
            if row.answer:
                continue
            if not row.options:
                silent_rows.append(row)
                continue
            rows_by_recommendation.setdefault(row.recommendation, []).append(row)
        groups = [*rows_by_recommendation.values()] or [[]]
        groups[0] += silent_rows
        return tuple(AnswerOffer(rows=tuple(rows)) for rows in groups)

    @property
    def retellings(self) -> tuple[MatterRow, ...]:
        """
        The other boards' rows that say something else there is to know.
        """
        return tuple(row for row in self.rows if row.note not in ("", self.note))

    @property
    def words_to_read(self) -> int:
        """
        How many words the person reads before answering.
        """
        offered = (option.text for offer in self.offers for option in offer.options)
        told = (self.title, self.note, *(row.note for row in self.retellings))
        return sum(len(text.split()) for text in (*told, *offered))

    @property
    def is_ranked(self) -> bool:
        """
        Whether a board says how long the answer takes or what waits for it, so that the
        matter's place in the order means something.
        """
        is_length_known = self.changed_lines is not None or self.trial_minutes > 0
        return is_length_known or self.held is not None

    @property
    def held_count(self) -> int:
        """
        How many things the matter holds up, at least itself.
        """
        return max(1, len(self.held or ()))


# %% what stands still for another reason


class NextToAct(StrEnum):
    """
    Who has to act before work that stands still goes on.
    """

    NOBODY = "Nobody is working on these"
    """
    No session has the work.
    """

    SOMETHING_ELSE = "These wait for something else"
    """
    A session has the work and waits, for a machine, a limit or another board.
    """

    NOT_BEGUN = "Nobody has begun these, and held work waits for them"
    """
    A map has the work as a step, and nothing before it is left to do.
    """

    NOT_KNOWN = "The boards do not say who works on these"
    """
    No row says whether a session has the work.
    """

    @classmethod
    def from_rows(cls, *, rows: tuple[BoardRow[BoardItem], ...]) -> NextToAct:
        """
        :param rows: The rows of one piece of work on hold.
        :return: Who has to act, by the first row that says.
        """
        answers = [
            row.content.worked_on for row in rows if row.content.worked_on is not None
        ]
        if not answers:
            return cls.NOT_KNOWN
        return cls.SOMETHING_ELSE if any(answers) else cls.NOBODY


@dataclass(frozen=True, kw_only=True)
class StandingWork(ShownWork):
    """
    Work that stands still for another reason than an answer of the person.
    """

    next_to_act: NextToAct
    """
    Who has to act.
    """

    board_titles: tuple[str, ...]
    """
    The boards that hold it.
    """
