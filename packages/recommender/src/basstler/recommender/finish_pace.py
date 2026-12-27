"""
How fast work really got finished lately, read from the days and sizes of finished work.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, timedelta
from statistics import median

from basstler.recommender.area_scope import AreaScope
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.noted_work import CountedPiece, CountOrigin
from basstler.recommender.observations import ObservedWork
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.phd_problem import JudgedFinish
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.weekly_pace import WeeklyPace

# %% what was finished


@dataclass(frozen=True, kw_only=True)
class FinishedPiece:
    """
    One piece of finished work.
    """

    day: date
    """
    The day it was finished.
    """

    points: float
    """
    What it counts for.
    """

    area_names: tuple[str, ...]
    """
    The areas its points are split between, none when nothing says.
    """

    is_size_known: bool = True
    """
    Whether anything says how large it is.
    """

    origin: CountOrigin = CountOrigin.LANDED
    """
    What says that it was done.
    """

    was_merged: bool = False
    """
    Whether a pull request with it was read as merged.
    """

    title: str | None = None
    """
    What it was, ``None`` when nothing says.
    """

    def points_for(self, *, area_name: str | None) -> float:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: Its points for that area.
        """
        served = self.area_names or (None,)
        return self.points / len(served) if area_name in served else 0

    def is_same_as(self, *, noted: CountedPiece) -> bool:
        """
        :param noted: Work the owner noted.
        :return: Whether the note says this was done on the same day.
        """
        return (
            self.title is not None
            and noted.text is not None
            and noted.done.day == self.day
            and noted.text.strip().casefold() == self.title.strip().casefold()
        )


@dataclass(frozen=True, kw_only=True)
class FinishedWork:
    """
    Everything known to be finished, up to the last look.
    """

    pieces: tuple[FinishedPiece, ...]
    """
    Each piece.
    """

    seen_until: date
    """
    The last day it is known for.
    """

    unsure_titles: tuple[str, ...] = ()
    """
    The finished work that may have served the PhD and is not counted for it.
    """

    credited_merges: tuple[SeenPullRequest, ...] = ()
    """
    Each merged pull request whose credit was read, those left out as somebody else's
    included.
    """

    counted_weeks: int = 8
    """
    How many full weeks before :attr:`seen_until` the pace is read from.
    """

    least_weeks_with_work: int = 4
    """
    The fewest of them that must have finished work before they say how fast it goes.
    """

    @classmethod
    def from_knowledge(
        cls,
        *,
        knowledge: OwnerKnowledge,
        policy: PriorityPolicy,
        assumed_size_bucket: SizeBucket,
        day: date,
    ) -> FinishedWork:
        """
        :param knowledge: What the owner's private inputs say.
        :param policy: The policy naming the sizes and areas.
        :param assumed_size_bucket: What finished work counts as that nothing sizes.
        :param day: The day it is looked at.
        :return: The work the last look found finished for certain, each pull request
            once, and what the owner noted besides.
        """
        scope = knowledge.area_scope_under(policy=policy)
        counted_works = {}
        credited_merges = {
            seen.work_name: seen for seen in knowledge.observations.merges_by_others
        }
        for work in knowledge.observations.works:
            end = knowledge.aims.certain_end_of(work_name=work.work_name)
            if end is None or end.state is not SetAsideReason.FINISHED:
                continue
            seen = work.pull_request
            if seen is not None and seen.merge_credit is not None:
                credited_merges[seen.work_name] = seen
                if not seen.merge_credit.is_counted:
                    continue
            landed_name = work.work_name if seen is None else seen.work_name
            counted_works.setdefault(landed_name, work)
        judged_works = [
            (
                work,
                knowledge.finished_parts.judgement_of(
                    work_name=work.work_name, pull_request_name=landed_name
                ),
            )
            for landed_name, work in counted_works.items()
        ]
        landed = tuple(
            cls._landed_piece(
                work=work,
                judged=judged,
                knowledge=knowledge,
                scope=scope,
                assumed_size_bucket=assumed_size_bucket,
            )
            for work, judged in judged_works
        )
        made_at = knowledge.observations.made_at
        return cls(
            pieces=(
                *landed,
                *(
                    FinishedPiece(
                        day=noted.done.day,
                        points=noted.done.points,
                        area_names=(noted.done.focus_area_name,),
                        origin=noted.origin,
                        title=noted.text,
                    )
                    for noted in knowledge.unplanned_work_under(scope=scope).pieces
                    if not any(piece.is_same_as(noted=noted) for piece in landed)
                ),
            ),
            seen_until=day if made_at is None else min(day, made_at.date()),
            unsure_titles=tuple(
                judged.title
                for _, judged in judged_works
                if judged is not None and judged.unsure
            ),
            credited_merges=tuple(credited_merges.values()),
        )

    @staticmethod
    def _landed_piece(
        *,
        work: ObservedWork,
        judged: JudgedFinish | None,
        knowledge: OwnerKnowledge,
        scope: AreaScope,
        assumed_size_bucket: SizeBucket,
    ) -> FinishedPiece:
        """
        :param work: Finished work.
        :param judged: What a reader said it did for the PhD, ``None`` when nobody read
            it.
        :param knowledge: What the owner's private inputs say.
        :param scope: Which work counts for which area.
        :param assumed_size_bucket: What it counts as when nothing sizes it.
        :return: The piece, for the PhD whenever the reader was sure that it served it
            and for the area it has besides whenever they were not.
        """
        bucket = knowledge.size_bucket_of_observed(work=work, policy=scope.policy)
        correction = knowledge.correction_by_work_name.get(work.work_name)
        area_names = (
            (scope.phd_area_name,)
            if judged is not None
            and judged.is_for_phd
            and scope.phd_area_name is not None
            else scope.areas_counted(
                judged_area_name=(
                    None if correction is None else correction.focus_area_name
                ),
                label=knowledge.planned_area_of(
                    work=work.work, label=work.focus_area_name
                ),
                work_name=work.work_name if judged is None else None,
            )
        )
        return FinishedPiece(
            day=work.end.seen_at,
            points=(bucket or assumed_size_bucket).points,
            is_size_known=bucket is not None,
            area_names=area_names,
            was_merged=work.pull_request is not None and work.pull_request.was_merged,
            title=work.title if judged is None else judged.title,
        )

    def merge_count_since(self, *, credit: MergeCredit, first_day: date) -> int:
        """
        :param credit: Whose work the pull requests are.
        :param first_day: A day.
        :return: How many of :attr:`credited_merges` were merged that day or later.
        """
        return sum(
            seen.merge_credit is credit
            and seen.merged_on is not None
            and seen.merged_on >= first_day
            for seen in self.credited_merges
        )

    @property
    def _counted_mondays(self) -> tuple[date, ...]:
        """
        The first day of each week the pace is read from, the latest first.
        """
        monday = self.seen_until - timedelta(days=self.seen_until.weekday())
        return tuple(
            monday - timedelta(weeks=weeks)
            for weeks in range(1, self.counted_weeks + 1)
        )

    @property
    def first_counted_day(self) -> date:
        """
        The first day of the weeks the pace is read from.
        """
        return self._counted_mondays[-1]

    @property
    def pace(self) -> WeeklyPace | None:
        """
        The points finished a week over all areas, ``None`` when too few weeks have
        finished work.
        """
        mondays = self._counted_mondays
        last_day = mondays[0] + timedelta(days=6)
        counted = [
            piece for piece in self.pieces if mondays[-1] <= piece.day <= last_day
        ]
        points_by_monday = Counter(dict.fromkeys(mondays, 0))
        for piece in counted:
            points_by_monday[piece.day - timedelta(days=piece.day.weekday())] += (
                piece.points
            )
        week_points = list(points_by_monday.values())
        if sum(points > 0 for points in week_points) < self.least_weeks_with_work:
            return None
        return WeeklyPace(
            middle=median(week_points),
            lowest=min(week_points),
            highest=max(week_points),
            unsized_count=sum(not piece.is_size_known for piece in counted),
        )

    def pace_of(self, *, area_name: str | None) -> WeeklyPace | None:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: The same as :attr:`pace` for the work of that area alone.
        """
        return replace(
            self,
            pieces=tuple(
                replace(piece, points=points)
                for piece in self.pieces
                if (points := piece.points_for(area_name=area_name)) > 0
            ),
        ).pace
