"""
Whether more new things begin on the days a piece of work goes quiet than on others.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cached_property
from random import Random

from basstler.recommender.finishing_habits import QuietPiece
from basstler.recommender.spread import Spread
from basstler.recommender.wording import CountedNoun
from basstler.recommender.work_findings import (
    FindingBasis,
    FindingConfidence,
    WorkFinding,
)
from basstler.recommender.work_habit import WorkHabit

# %% one kind of day against another


@dataclass(frozen=True, kw_only=True)
class DayComparison:
    """
    How many new things appeared around the day one piece went quiet and around the days
    it is compared with.
    """

    day: date
    """
    The day it went quiet.
    """

    quiet_count: int
    """
    In how many other plans and repositories something new appeared around that day.
    """

    ordinary_count: float
    """
    In how many around the days it is compared with, on average.
    """


@dataclass(frozen=True, kw_only=True)
class ComparedDays:
    """
    The quiet days with the days they are compared with.
    """

    comparisons: tuple[DayComparison, ...]
    """
    One for each piece that has days to compare with.
    """

    draw_count: int = 10_000
    """
    How many times chance is drawn.
    """

    seed: int = 1
    """
    What the draws are made from, so that the same days always give the same answer.
    """

    @property
    def quiet_mean(self) -> float:
        """
        How many places got something new around a quiet day, on average.
        """
        return Spread(
            values=tuple(comparison.quiet_count for comparison in self.comparisons)
        ).mean

    @property
    def ordinary_mean(self) -> float:
        """
        How many did around the days compared with, on average.
        """
        return Spread(
            values=tuple(comparison.ordinary_count for comparison in self.comparisons)
        ).mean

    @cached_property
    def extra_by_day(self) -> dict[date, float]:
        """
        How many more there were than usual by quiet day, added up over the pieces that
        share it.
        """
        extra: dict[date, float] = defaultdict(float)
        for comparison in self.comparisons:
            extra[comparison.day] += comparison.quiet_count - comparison.ordinary_count
        return dict(extra)

    @cached_property
    def chance_of_as_many(self) -> float:
        """
        How often there would be as many more than usual, or even more, if each day were
        as likely to have had less.
        """
        extras = tuple(self.extra_by_day.values())
        random = Random(self.seed)
        reached_count = sum(
            sum(extra * random.choice((1, -1)) for extra in extras) >= sum(extras)
            for _ in range(self.draw_count)
        )
        return (reached_count + 1) / (self.draw_count + 1)


# %% the habit


@dataclass(frozen=True, kw_only=True)
class NewIdeasAroundQuiet(WorkHabit):
    """
    Whether new plans, pieces, issues and pull requests appear elsewhere when a piece
    goes quiet.
    """

    pause: timedelta = timedelta(days=21)
    """
    How long nobody has to touch a piece for it to count as quiet.
    """

    days_around: int = 1
    """
    How many days before and after a day belong to it.
    """

    weeks_around: int = 4
    """
    How many weeks before and after a quiet day its weekday is compared with.
    """

    most_chance: float = 0.01
    """
    How often chance alone may give such a difference at most, to call it shown.
    """

    proof_ratio: float = 1.5
    """
    How many times as many new things as usual there would have to be to call it shown.
    """

    @cached_property
    def places_by_day(self) -> dict[date, frozenset[str]]:
        """
        The plans something was written into or begun in on each day, and the
        repositories an issue or a pull request no plan names was opened in.
        """
        places: dict[date, set[str]] = defaultdict(set)
        for piece in self.past.pieces:
            if not piece.is_from_before_record:
                places[piece.written_at.date()].add(piece.reference.plan_id)
        for piece in self.past.started_pieces:
            if piece.is_start_known:
                places[piece.started_at.date()].add(piece.reference.plan_id)
        for opened in self.past.opened_works:
            places[opened.opened_at.date()].add(opened.repository.full_name)
        return {day: frozenset(names) for day, names in places.items()}

    @cached_property
    def quiet_pieces(self) -> tuple[QuietPiece, ...]:
        """
        Every piece that went quiet after the record had begun.
        """
        pieces = self.past.started_pieces
        last_days = (
            piece.went_quiet_on(pause=self.pause, looked_at=self.past.looked_at)
            for piece in pieces
        )
        return tuple(
            QuietPiece(piece=piece, last_day=last_day)
            for piece, last_day in zip(pieces, last_days, strict=True)
            if last_day is not None and last_day >= self._first_day
        )

    @property
    def _first_day(self) -> date:
        """
        The first day whose day before is in the record too.
        """
        return self.past.record_start.date() + timedelta(days=self.days_around)

    @cached_property
    def _active_days(self) -> frozenset[date]:
        """
        The days any piece was worked on.
        """
        return frozenset(day for piece in self.past.pieces for day in piece.change_days)

    def _place_count(self, *, day: date, plan_id: str) -> int:
        """
        :param day: A day.
        :param plan_id: The plan to leave out.
        :return: In how many places something new appeared around it.
        """
        places = frozenset().union(
            *(
                self.places_by_day.get(day + timedelta(days=distance), frozenset())
                for distance in range(-self.days_around, self.days_around + 1)
            )
        )
        return len(places - {plan_id})

    def _own_days(self, *, quiet: QuietPiece) -> Iterator[date]:
        """
        :param quiet: A piece that went quiet.
        :return: The days before it was worked on too.
        """
        for day in quiet.piece.change_days:
            if self._first_day <= day < quiet.last_day:
                yield day

    def _same_weekdays(self, *, quiet: QuietPiece) -> Iterator[date]:
        """
        :param quiet: A piece that went quiet.
        :return: The same weekday in the weeks around, where any work was done.
        """
        last_day = self.past.looked_at.date() - timedelta(days=self.days_around)
        for weeks in range(-self.weeks_around, self.weeks_around + 1):
            day = quiet.last_day + timedelta(weeks=weeks)
            is_seen = self._first_day <= day <= last_day
            if weeks and is_seen and day in self._active_days:
                yield day

    def _compared_with(self, *, days_of: Callable[..., Iterator[date]]) -> ComparedDays:
        """
        :param days_of: Gives the days a quiet piece is compared with.
        :return: Every quiet piece that has any, with what appeared around them.
        """
        comparisons = []
        for quiet in self.quiet_pieces:
            plan_id = quiet.piece.reference.plan_id
            ordinary_counts = tuple(
                self._place_count(day=day, plan_id=plan_id)
                for day in days_of(quiet=quiet)
            )
            if ordinary_counts:
                comparisons.append(
                    DayComparison(
                        day=quiet.last_day,
                        quiet_count=self._place_count(
                            day=quiet.last_day, plan_id=plan_id
                        ),
                        ordinary_count=Spread(values=ordinary_counts).mean,
                    )
                )
        return ComparedDays(comparisons=tuple(comparisons))

    @cached_property
    def against_own_days(self) -> ComparedDays:
        """
        The quiet days against the other days the same piece was worked on.
        """
        return self._compared_with(days_of=self._own_days)

    @cached_property
    def against_same_weekday(self) -> ComparedDays:
        """
        The quiet days against the same weekday in the weeks around.
        """
        return self._compared_with(days_of=self._same_weekdays)

    @property
    def _weekday_text(self) -> str:
        """
        A sentence on :attr:`against_same_weekday`, empty when there is none.
        """
        weekdays = self.against_same_weekday
        if not weekdays.comparisons:
            return ""
        is_beyond_chance = weekdays.chance_of_as_many < self.most_chance
        return (
            f"Against the same weekday in the weeks around: {weekdays.quiet_mean:.1f} "
            f"and {weekdays.ordinary_mean:.1f}, over {len(weekdays.comparisons)} "
            f"pieces{'' if is_beyond_chance else ', which chance alone can give'}. "
        )

    @property
    def _is_beyond_chance(self) -> bool:
        """
        Whether chance alone seldom gives as many more as :attr:`against_own_days` has.
        """
        return self.against_own_days.chance_of_as_many < self.most_chance

    @property
    def _is_ratio_reached(self) -> bool:
        """
        Whether there were :attr:`proof_ratio` times as many as on the ordinary days.
        """
        own = self.against_own_days
        return own.quiet_mean >= self.proof_ratio * own.ordinary_mean

    @property
    def _missed_text(self) -> str:
        """
        Which marks set before looking were missed, empty when none was.
        """
        own = self.against_own_days
        missed = [
            text
            for text, is_reached in (
                ("the ratio was not reached", self._is_ratio_reached),
                ("chance alone can give this", self._is_beyond_chance),
            )
            if not is_reached
        ]
        if not missed:
            return ""
        ratio = (
            ""
            if self._is_ratio_reached
            else f" It had to be {self.proof_ratio} times as many, and it was "
            f"{own.quiet_mean / own.ordinary_mean:.1f}."
        )
        return f" Not shown: {', and '.join(missed)}.{ratio}"

    def finding(self) -> WorkFinding | None:
        own = self.against_own_days
        if len(own.comparisons) < self.least_measured_count:
            return None
        missed = self._missed_text
        days = CountedNoun(count=len(own.extra_by_day), singular="day").text
        mark = (
            ""
            if missed
            else f"The mark set before looking was {self.proof_ratio} times as many, "
            "and it was reached. "
        )
        return WorkFinding(
            id="new-ideas-around-quiet",
            week=self.monday,
            title=(
                "Not shown: more new ideas when a piece goes quiet"
                if missed
                else "When a piece goes quiet, more new things begin elsewhere"
            ),
            text=(
                "On the days around a piece going quiet, new things appeared in about "
                f"{own.quiet_mean:.0f} other plans or repositories, against "
                f"{own.ordinary_mean:.0f} on that piece's ordinary days.{missed}"
            ),
            evidence=(
                f"{len(own.comparisons)} pieces that went quiet on {days}: "
                f"{own.quiet_mean:.1f} against {own.ordinary_mean:.1f}. "
                f"{self._weekday_text}{mark}New things are plans, pieces, issues and "
                "pull requests in every place that can be read. The ordinary days all "
                "come before the quiet one, so where more begins from month to month, "
                "that alone gives a part of the difference. Another explanation: on "
                "days with more work, more of everything begins."
            ),
            basis=FindingBasis.OBSERVED,
            confidence=FindingConfidence.LOW,
            try_this=(
                "Nothing to change from this. Write each new idea down, so that a "
                "later look can say more."
                if missed
                else "Write the idea down, then do one more step on the open piece."
            ),
        )
