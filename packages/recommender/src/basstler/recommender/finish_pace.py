"""
How fast work really got finished lately, read from the days and sizes of finished work.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, timedelta
from statistics import median

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import SetAsideReason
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

    is_size_known: bool
    """
    Whether anything says how large it is.
    """

    area_names: tuple[str, ...]
    """
    The areas its points are split between, none when nothing says.
    """

    def points_for(self, *, area_name: str | None) -> float:
        """
        :param area_name: A focus area, ``None`` for work serving none.
        :return: Its points for that area.
        """
        served = self.area_names or (None,)
        return self.points / len(served) if area_name in served else 0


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
        :return: The work the last look found finished for certain.
        """
        scope = knowledge.area_scope_under(policy=policy)
        pieces = []
        for work in knowledge.observations.works:
            end = knowledge.aims.certain_end_of(work_name=work.work_name)
            if end is None or end.state is not SetAsideReason.FINISHED:
                continue
            bucket = knowledge.size_bucket_of_observed(work=work, policy=policy)
            correction = knowledge.correction_by_work_name.get(work.work_name)
            pieces.append(
                FinishedPiece(
                    day=end.seen_at,
                    points=(bucket or assumed_size_bucket).points,
                    is_size_known=bucket is not None,
                    area_names=scope.areas_counted(
                        judged_area_name=(
                            None if correction is None else correction.focus_area_name
                        ),
                        label=work.focus_area_name,
                        work_name=work.work_name,
                    ),
                )
            )
        made_at = knowledge.observations.made_at
        return cls(
            pieces=tuple(pieces),
            seen_until=day if made_at is None else min(day, made_at.date()),
        )

    @property
    def pace(self) -> WeeklyPace | None:
        """
        The points finished a week over all areas, ``None`` when too few weeks have
        finished work.
        """
        monday = self.seen_until - timedelta(days=self.seen_until.weekday())
        mondays = [
            monday - timedelta(weeks=weeks)
            for weeks in range(1, self.counted_weeks + 1)
        ]
        counted = [piece for piece in self.pieces if mondays[-1] <= piece.day < monday]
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
