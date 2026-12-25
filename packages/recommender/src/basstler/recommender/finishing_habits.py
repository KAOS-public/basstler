"""
What the past shows of starting work and of bringing it to an end.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import cached_property
from itertools import pairwise

from basstler.recommender.start_limit import ReplayedPast, StartLimit
from basstler.recommender.work_findings import FindingConfidence, WorkFinding
from basstler.recommender.work_habit import CalendarWeek, WorkHabit
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_past import Outcome, PlannedPiece

# %% started and not finished


@dataclass(frozen=True, kw_only=True)
class HalfFinishedWork(WorkHabit):
    """
    How much work is started and not finished, and how that changed.
    """

    limits: tuple[timedelta, ...] = (
        timedelta(days=30),
        timedelta(days=60),
        timedelta(days=90),
    )
    """
    The times after the start the end of work is looked for in, at least two, rising.
    """

    untouched_for: timedelta = timedelta(days=21)
    """
    How long nobody touched a piece for it to be told apart.
    """

    @cached_property
    def open_count_by_day(self) -> dict[date, int]:
        """
        How many pieces were half finished on the first day of each month and on the day
        of the look.
        """
        start = self.past.record_start.date()
        looked_on = self.past.looked_at.date()
        days = (
            start + timedelta(days=count)
            for count in range(1, (looked_on - start).days)
        )
        counts = {
            day: len(
                self.past.half_finished_at(moment=datetime.combine(day, time(), UTC))
            )
            for day in days
            if day.day == 1
        }
        return counts | {
            looked_on: len(self.past.half_finished_at(moment=self.past.looked_at))
        }

    @property
    def outcomes(self) -> dict[timedelta, Outcome]:
        """
        What became of the started pieces within each limit.
        """
        return {limit: self.past.outcome_within(limit=limit) for limit in self.limits}

    @property
    def outcome_of_the_rest(self) -> Outcome:
        """
        What became by the second limit of the pieces still open at the first.
        """
        first, second = self.limits[:2]
        rest = tuple(
            piece
            for piece in self.past.followed_pieces
            if piece.ended_at is None or piece.ended_at - piece.started_at > first
        )
        return self.past.outcome_within(limit=second, pieces=rest)

    @property
    def untouched_count(self) -> int:
        """
        How many half finished pieces nobody touched for :attr:`untouched_for`.
        """
        latest_day = (self.past.looked_at - self.untouched_for).date()
        return sum(
            piece.change_days[-1] <= latest_day
            for piece in self.past.half_finished_at(moment=self.past.looked_at)
        )

    @property
    def grew_most_months(self) -> bool:
        """
        Whether the number rose in at least three of four steps.
        """
        steps = list(pairwise(self.open_count_by_day.values()))
        rises = sum(later > earlier for earlier, later in steps)
        return bool(steps) and rises >= 0.75 * len(steps)

    def finding(self) -> WorkFinding | None:
        open_count = self.open_count_by_day[self.past.looked_at.date()]
        if not open_count:
            return None
        start = self.past.record_start
        open_pieces = CountedNoun(count=open_count, singular="piece").text
        counts = ", ".join(
            f"{day.day} {day:%B} {count}"
            for day, count in self.open_count_by_day.items()
        )
        shares = ", ".join(
            f"{limit.days} days {outcome.finished_count} of {outcome.case_count}"
            for limit, outcome in self.outcomes.items()
        )
        first = self.outcomes[self.limits[0]]
        rest = self.outcome_of_the_rest
        return WorkFinding(
            id="half-finished-work",
            week=self.monday,
            title=f"{open_pieces} of work started and not finished",
            text=(
                f"{first.finished_share:.0%} of what you start is finished within "
                f"{self.limits[0].days} days. Of {rest.case_count} pieces still open "
                f"then, {rest.finished_count} were finished in the "
                f"{(self.limits[1] - self.limits[0]).days} days after. Today "
                f"{self.untouched_count} of the {open_count} open pieces were not "
                f"touched for {self.untouched_for.days} days. This says nothing about "
                "whether the work is good."
            ),
            evidence=(
                f"Started and not finished: {counts}. Finished within {shares} pieces "
                "that are old enough to know. The record begins on "
                f"{start.day} {start:%B}, so the first numbers are too low. Another "
                "explanation: some pieces wait for a reviewer or for other work, and "
                "some may be over without a plan saying so. Papers and private "
                "repositories are not seen."
            ),
            basis=self.basis_of(case_count=open_count),
            confidence=(
                FindingConfidence.HIGH
                if self.grew_most_months
                else FindingConfidence.MEDIUM
            ),
            try_this=(
                "Once a week, pick one open piece and end it: finish it by a day you "
                "choose, or close it with one sentence that says what you learned."
            ),
        )


# %% where work stops


@dataclass(frozen=True, kw_only=True)
class StartsAroundQuiet:
    """
    How much new work began just before work went quiet.
    """

    near_count: int
    """
    The pieces of other plans started in the days before.
    """

    usual_count: float
    """
    As many as started in the same days some weeks earlier and later, on average.
    """


@dataclass(frozen=True, kw_only=True)
class QuietPiece:
    """
    A piece nobody touched for a long time.
    """

    piece: PlannedPiece
    """
    The piece.
    """

    last_day: date
    """
    The last day it was worked on before.
    """

    @property
    def days_after_start(self) -> int:
        """
        How long after its start it was last worked on.
        """
        return (self.last_day - self.piece.started_at.date()).days


@dataclass(frozen=True, kw_only=True)
class StopsInTheFirstDays(WorkHabit):
    """
    Whether work that stops does so soon after its start.
    """

    pause: timedelta = timedelta(days=21)
    """
    How long nobody has to touch a piece for it to count as quiet.
    """

    first_days: int = 3
    """
    How many days after the start are its first days.
    """

    comparison_shift: timedelta = timedelta(days=14)
    """
    How far away the days are that say how much is usually started.
    """

    @cached_property
    def known_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The followed pieces that began long enough ago to have gone quiet.
        """
        latest_start = self.past.looked_at - self.pause
        return tuple(
            piece
            for piece in self.past.followed_pieces
            if piece.started_at <= latest_start
        )

    @cached_property
    def quiet_pieces(self) -> tuple[QuietPiece, ...]:
        """
        Those of them that went quiet, the one started first leading.
        """
        return tuple(
            QuietPiece(piece=piece, last_day=last_day)
            for piece in self.known_pieces
            if (
                last_day := piece.went_quiet_on(
                    pause=self.pause, looked_at=self.past.looked_at
                )
            )
            is not None
        )

    def early_count_among(self, *, quiet_pieces: tuple[QuietPiece, ...]) -> int:
        """
        :param quiet_pieces: Some quiet pieces.
        :return: How many were last touched in their first days.
        """
        return sum(quiet.days_after_start <= self.first_days for quiet in quiet_pieces)

    @property
    def holds_in_both_halves(self) -> bool:
        """
        Whether most quiet pieces stopped early, in the earlier half and in the later.
        """
        middle = len(self.quiet_pieces) // 2
        halves = (self.quiet_pieces[:middle], self.quiet_pieces[middle:])
        return all(
            2 * self.early_count_among(quiet_pieces=half) > len(half) for half in halves
        )

    def _starts_elsewhere(self, *, until: date, plan_ids: frozenset[str]) -> int:
        """
        :param until: The last of some days, as many as :attr:`first_days`.
        :param plan_ids: The plans to leave out.
        :return: How many pieces of other plans were started on them.
        """
        first = until - timedelta(days=self.first_days - 1)
        return sum(
            first <= piece.started_at.date() <= until
            for piece in self.past.started_pieces
            if piece.is_start_known and piece.reference.plan_id not in plan_ids
        )

    @property
    def starts_around_quiet(self) -> StartsAroundQuiet:
        """
        Whether more is started just before work goes quiet, each such day counted once.
        """
        near_count = 0
        usual_count = 0.0
        for day in {quiet.last_day for quiet in self.quiet_pieces}:
            plan_ids = frozenset(
                quiet.piece.reference.plan_id
                for quiet in self.quiet_pieces
                if quiet.last_day == day
            )
            earlier, later = day - self.comparison_shift, day + self.comparison_shift
            first_seen = earlier - timedelta(days=self.first_days - 1)
            is_seen_around = (
                first_seen >= self.past.record_start.date()
                and later <= self.past.looked_at.date()
            )
            if is_seen_around:
                near_count += self._starts_elsewhere(until=day, plan_ids=plan_ids)
                usual_count += (
                    self._starts_elsewhere(until=earlier, plan_ids=plan_ids)
                    + self._starts_elsewhere(until=later, plan_ids=plan_ids)
                ) / 2
        return StartsAroundQuiet(near_count=near_count, usual_count=usual_count)

    @property
    def is_pushed_aside(self) -> bool:
        """
        Whether at least half as much again is started just before work goes quiet.
        """
        starts = self.starts_around_quiet
        return starts.near_count >= 1.5 * starts.usual_count

    def finding(self) -> WorkFinding | None:
        quiet_count = len(self.quiet_pieces)
        if quiet_count < 2 or not self.holds_in_both_halves:
            return None
        early_count = self.early_count_among(quiet_pieces=self.quiet_pieces)
        first_day_count = sum(
            quiet.days_after_start == 0 for quiet in self.quiet_pieces
        )
        push_aside = (
            ""
            if self.is_pushed_aside
            else ", so new ideas are not seen to push old work aside"
        )
        starts = self.starts_around_quiet
        return WorkFinding(
            id="stops-in-the-first-days",
            week=self.monday,
            title="Work that stops, stops in its first days",
            text=(
                f"{early_count} of the {quiet_count} pieces that lay still for "
                f"{self.pause.days} days or more were last touched within "
                f"{self.first_days} days after they began. So the moment to protect a "
                "piece is right after its start."
            ),
            evidence=(
                f"{len(self.known_pieces)} pieces followed from their start, "
                f"{quiet_count} lay still, {first_day_count} of them since the day they "
                "began. In the days just before, "
                f"{starts.near_count} other pieces were started, against "
                f"{starts.usual_count:.0f} on usual days{push_aside}. This was noticed while "
                "looking, not predicted. Another explanation: most pieces are small and "
                "are worked on in their first days only, and some then wait for review."
            ),
            basis=self.basis_of(case_count=quiet_count),
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                "On the day you start a piece, choose the day of its next step before "
                "you open anything new."
            ),
        )


# %% a limit on new work


@dataclass(frozen=True, kw_only=True)
class LimitOnNewWork(WorkHabit):
    """
    How much more is written down than ends, and what a limit would have done.
    """

    most_open: int = 40
    """
    How many open pieces the second rule allows.
    """

    closed_after: timedelta = timedelta(days=30)
    """
    When the replay closes a piece with a verdict, where it closes any.
    """

    least_kept_share: float = 0.8
    """
    The part of the finished work a rule has to keep not to stand in its way.
    """

    @cached_property
    def growing_week_count(self) -> int:
        """
        In how many full weeks more pieces were written down than ended.
        """
        written = Counter(
            CalendarWeek.holding(moment=piece.written_at) for piece in self.past.pieces
        )
        ended = Counter(
            CalendarWeek.holding(moment=piece.ended_at)
            for piece in self.past.pieces
            if piece.ended_at is not None
        )
        return sum(written[week] > ended[week] for week in self.full_weeks)

    def _replayed(self, *, closed_after: timedelta | None) -> tuple[ReplayedPast, ...]:
        """
        :param closed_after: When a piece is closed with a verdict, ``None`` for never.
        :return: The past under "one new for each one ended", under the most open pieces
            and without a limit.
        """
        limits = (
            StartLimit.one_for_each_ended(past=self.past, closed_after=closed_after),
            StartLimit(most_open=self.most_open, closed_after=closed_after),
            StartLimit(
                most_open=len(self.past.started_pieces), closed_after=closed_after
            ),
        )
        return tuple(limit.replay(past=self.past) for limit in limits)

    @cached_property
    def without_verdicts(self) -> tuple[ReplayedPast, ...]:
        """
        What the rules would have done alone, the last one being the real past.
        """
        return self._replayed(closed_after=None)

    @cached_property
    def with_verdicts(self) -> tuple[ReplayedPast, ...]:
        """
        What they would have done where stuck pieces are closed with a verdict.
        """
        return self._replayed(closed_after=self.closed_after)

    @property
    def needs_verdicts(self) -> bool:
        """
        Whether both rules alone lose too much finished work, and closing stuck pieces
        without any limit does not.
        """
        enough = self.least_kept_share * self.without_verdicts[-1].finished_count
        *limited, _ = self.without_verdicts
        return (
            all(replayed.finished_count < enough for replayed in limited)
            and self.with_verdicts[-1].finished_count >= enough
        )

    def finding(self) -> WorkFinding | None:
        if not self.needs_verdicts:
            return None
        one_for_one, at_most, real = self.without_verdicts
        one_for_one_closing, at_most_closing, only_closing = self.with_verdicts
        week_count = len(self.full_weeks)
        return WorkFinding(
            id="limit-on-new-work",
            week=self.monday,
            title="Ending open pieces helps more than forbidding new ones",
            text=(
                f"In {self.growing_week_count} of {week_count} weeks you wrote down "
                "more pieces than you ended. I played two limits on your past. Alone, "
                "both would have blocked you, because stuck pieces keep all the places. "
                "What made room was closing stuck pieces with a short verdict."
            ),
            evidence=(
                f"Really {real.half_finished_count} open and {real.finished_count} "
                f"finished. One new for each one ended: {one_for_one.finished_count} "
                f"finished, {one_for_one.never_begun_count} never begun. At most "
                f"{self.most_open} open: {at_most.finished_count} finished, "
                f"{at_most.never_begun_count} never begun. With a verdict on each piece open for "
                f"{self.closed_after.days} days: {one_for_one_closing.finished_count} "
                f"and {at_most_closing.finished_count} finished, and without any limit "
                f"{only_closing.finished_count} finished, "
                f"{only_closing.half_finished_count} open, "
                f"{only_closing.closed_count} closed. The history cannot show whether "
                "you would have used the free time to finish, or which ideas you would "
                f"have missed. The {self.closed_after.days} days are only for this test."
            ),
            basis=self.basis_of(case_count=len(self.past.started_pieces)),
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                "When a new idea pulls you, write it in the ideas list first. Start it "
                "after you ended one open piece, by a result or by one sentence."
            ),
        )


# %% ideas nobody started


@dataclass(frozen=True, kw_only=True)
class IdeasThatWait(WorkHabit):
    """
    Whether what is not started soon after it was written down is started later.
    """

    soon: timedelta = timedelta(days=14)
    """
    How long after it was written a piece counts as started soon.
    """

    later: timedelta = timedelta(days=30)
    """
    How long after that its start is looked for.
    """

    most_late_share: float = 0.25
    """
    Below which part of them started later they count as ideas.
    """

    @cached_property
    def waiting_pieces(self) -> tuple[PlannedPiece, ...]:
        """
        The pieces not started or over soon, written long enough ago to know.
        """
        latest_written = self.past.looked_at - self.soon - self.later
        return tuple(
            piece
            for piece in self.past.pieces
            if not piece.is_set_aside
            and not piece.is_from_before_record
            and piece.written_at <= latest_written
            and all(
                moment is None or moment > piece.written_at + self.soon
                for moment in (piece.started_at, piece.ended_at)
            )
        )

    @property
    def late_start_count(self) -> int:
        """
        How many of them were started in the time after.
        """
        return sum(
            piece.started_at is not None
            and piece.started_at <= piece.written_at + self.soon + self.later
            for piece in self.waiting_pieces
        )

    def finding(self) -> WorkFinding | None:
        case_count = len(self.waiting_pieces)
        if self.late_start_count >= self.most_late_share * case_count:
            return None
        return WorkFinding(
            id="ideas-that-wait",
            week=self.monday,
            title="What you do not start soon is an idea, not a debt",
            text=(
                f"{case_count} pieces were written down and not started within "
                f"{self.soon.days} days. Only {self.late_start_count} of them began in "
                f"the {self.later.days} days after. So a plan full of them does not say "
                "what you will do next."
            ),
            evidence=(
                f"{self.late_start_count} of {case_count} pieces old enough to know. "
                "Another explanation: many wait for other pieces of the same plan that "
                "come first. Nothing here says that an old idea is a bad one."
            ),
            basis=self.basis_of(case_count=case_count),
            confidence=FindingConfidence.MEDIUM,
            try_this=(
                "Keep them in the ideas list, where nothing gets lost. When you plan a "
                "week, take from it only what you will start that week."
            ),
        )
