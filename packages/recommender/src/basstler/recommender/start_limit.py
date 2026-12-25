"""
The past played again under a rule that lets new work begin only when there is room, to
see what the rule would have done.
"""

from __future__ import annotations

import heapq
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from basstler.recommender.work_past import PlannedPiece, WorkEnd, WorkPast

# %% what came of it


@dataclass(frozen=True, kw_only=True)
class ReplayedPast:
    """
    Where the work would stand today.
    """

    half_finished_count: int
    """
    How many pieces would be begun and not ended.
    """

    finished_count: int
    """
    How many would be finished.
    """

    closed_count: int
    """
    How many would be closed with a verdict instead.
    """

    never_begun_count: int
    """
    How many of the pieces that were begun would still wait for room.
    """


# %% the replay


class ReplayedEnd(StrEnum):
    """
    How a piece is over in the replay.
    """

    FINISHED = WorkEnd.FINISHED.value
    LEFT = WorkEnd.LEFT.value
    CLOSED = "closed"


@dataclass(kw_only=True)
class ReplayedWork:
    """
    What is underway while the past is played again.
    """

    closed_after: timedelta | None
    """
    See :attr:`StartLimit.closed_after`.
    """

    open_count: int = 0
    """
    How many pieces are begun and not ended.
    """

    count_by_end: Counter[ReplayedEnd] = field(default_factory=Counter)
    """
    How many pieces ended, by how.
    """

    ends_ahead: list[tuple[datetime, ReplayedEnd]] = field(default_factory=list)
    """
    When each piece underway will be over, as a heap; none for one that never is.
    """

    def begin(self, *, piece: PlannedPiece, moment: datetime) -> None:
        """
        :param piece: A piece.
        :param moment: When it begins now; it takes as long as it did.
        """
        self.open_count += 1
        duration = None if piece.end is None else piece.ended_at - piece.started_at
        end = None if piece.end is None else ReplayedEnd(piece.end.value)
        is_closed = self.closed_after is not None and (
            duration is None or duration > self.closed_after
        )
        if is_closed:
            duration, end = self.closed_after, ReplayedEnd.CLOSED
        if duration is not None:
            heapq.heappush(self.ends_ahead, (moment + max(duration, timedelta()), end))

    def end_next(self, *, until: datetime) -> datetime | None:
        """
        End the piece that is over first.

        :param until: The last moment that counts.
        :return: When it was over, ``None`` when none is by then.
        """
        if not self.ends_ahead or self.ends_ahead[0][0] > until:
            return None
        moment, end = heapq.heappop(self.ends_ahead)
        self.open_count -= 1
        self.count_by_end[end] += 1
        return moment


@dataclass(frozen=True, kw_only=True)
class StartLimit:
    """
    The rule that a piece may begin only while fewer than so many are open; until then
    it waits, first come first served.
    """

    most_open: int
    """
    How many pieces may be open at once.
    """

    closed_after: timedelta | None = None
    """
    How long after its start a piece that has not ended is closed with a verdict,
    ``None`` to leave it open.
    """

    @classmethod
    def one_for_each_ended(
        cls, *, past: WorkPast, closed_after: timedelta | None = None
    ) -> StartLimit:
        """
        :param past: The past.
        :param closed_after: See :attr:`closed_after`.
        :return: The rule "one new piece for each one ended", which keeps the number of
            pieces open when the record begins.
        """
        return cls(
            most_open=len(cls._underway_at_first(past=past)), closed_after=closed_after
        )

    @staticmethod
    def _underway_at_first(*, past: WorkPast) -> tuple[PlannedPiece, ...]:
        """
        :param past: The past.
        :return: The pieces begun when the record begins, which no rule can hold back.
        """
        return tuple(
            piece
            for piece in past.started_pieces
            if piece.started_at <= past.record_start
        )

    def replay(self, *, past: WorkPast) -> ReplayedPast:
        """
        :param past: The past.
        :return: Where the work would stand had the rule held from the record's start.
        """
        underway = self._underway_at_first(past=past)
        work = ReplayedWork(closed_after=self.closed_after)
        for piece in underway:
            work.begin(piece=piece, moment=piece.started_at)
        waiting: deque[PlannedPiece] = deque()
        for piece in past.started_pieces[len(underway) :]:
            self._end_until(work=work, waiting=waiting, until=piece.started_at)
            waiting.append(piece)
            self._begin_waiting(work=work, waiting=waiting, moment=piece.started_at)
        self._end_until(work=work, waiting=waiting, until=past.looked_at)
        return ReplayedPast(
            half_finished_count=work.open_count,
            finished_count=work.count_by_end[ReplayedEnd.FINISHED],
            closed_count=work.count_by_end[ReplayedEnd.CLOSED],
            never_begun_count=len(waiting),
        )

    def _end_until(
        self, *, work: ReplayedWork, waiting: deque[PlannedPiece], until: datetime
    ) -> None:
        """
        :param work: What is underway.
        :param waiting: The pieces waiting for room, which take each place as it frees.
        :param until: The moment to go on to.
        """
        while (moment := work.end_next(until=until)) is not None:
            self._begin_waiting(work=work, waiting=waiting, moment=moment)

    def _begin_waiting(
        self, *, work: ReplayedWork, waiting: deque[PlannedPiece], moment: datetime
    ) -> None:
        """
        :param work: What is underway.
        :param waiting: The pieces waiting for room.
        :param moment: The moment.
        """
        while waiting and work.open_count < self.most_open:
            work.begin(piece=waiting.popleft(), moment=moment)
