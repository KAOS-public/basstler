"""
What the shares of a week are made of: what the owner did themselves, or everything that
landed.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from basstler.recommender.area_scope import AreaScope
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.finish_pace import FinishedWork
from basstler.recommender.listed_finishes import ListedFinishes
from basstler.recommender.noted_work import CountedPiece, CountOrigin
from basstler.recommender.observations import SentReview
from basstler.recommender.owner_settings import ShareCounts, ShareCountsSetting
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import WorkDone
from basstler.recommender.shown_days import ListedTask
from basstler.recommender.work_task import TaskKind

# %% both ways to count


@dataclass(frozen=True, kw_only=True)
class CountedWork:
    """
    The work of every week, counted both ways.
    """

    own_time: tuple[CountedPiece, ...]
    """
    What the owner did: work done on the page, finished work of their lists, notes, days
    on papers and reviews.
    """

    landed: tuple[CountedPiece, ...]
    """
    Each merged pull request with a commit of theirs, whoever else worked on it.
    """

    counts: ShareCounts
    """
    Which of them the shares are made of.
    """

    @classmethod
    def from_finished(
        cls,
        *,
        knowledge: OwnerKnowledge,
        policy: PriorityPolicy,
        finished: FinishedWork,
        assumed_size_bucket: SizeBucket,
    ) -> CountedWork:
        """
        :param knowledge: What the owner's private inputs say.
        :param policy: The policy naming the sizes and areas.
        :param finished: The work finished so far.
        :param assumed_size_bucket: What work counts as that nothing sizes.
        :return: The work, counted by the owner's setting.
        """
        scope = knowledge.area_scope_under(policy=policy)
        listed = ListedFinishes(knowledge=knowledge)
        return cls(
            own_time=(
                *(
                    CountedPiece(done=done, origin=CountOrigin.LOGGED)
                    for done in knowledge.work_log.counted_once
                ),
                *(piece for finish in listed.finishes for piece in finish.pieces),
                *knowledge.unplanned_work_under(scope=scope).pieces,
                *cls._reviews_in(
                    knowledge=knowledge,
                    listed=listed,
                    scope=scope,
                    assumed_size_bucket=assumed_size_bucket,
                ),
            ),
            landed=tuple(
                CountedPiece(
                    done=WorkDone(
                        focus_area_name=area_name,
                        day=piece.day,
                        points=piece.points_for(area_name=area_name),
                    ),
                    origin=piece.origin,
                    text=piece.title,
                )
                for piece in finished.pieces
                if piece.was_merged
                for area_name in piece.area_names
            ),
            counts=knowledge.settings.in_effect(kind=ShareCountsSetting).value,
        )

    @classmethod
    def _reviews_in(
        cls,
        *,
        knowledge: OwnerKnowledge,
        listed: ListedFinishes,
        scope: AreaScope,
        assumed_size_bucket: SizeBucket,
    ) -> Iterator[CountedPiece]:
        """
        :param knowledge: What the owner's private inputs say.
        :param listed: The finished work of their lists.
        :param scope: Which work counts for which area.
        :param assumed_size_bucket: What a pull request counts as that nothing sizes.
        :return: Each review they sent for each area of its work, as listed where a list
            asked for it, unless they said on the page that week that this work is done,
            or a list's other work on it was finished then.
        """
        days_done = knowledge.work_log.days_by_work_name
        days_finished = listed.days_by_work_name
        for review in knowledge.observations.sent_reviews:
            week = review.day.isocalendar()[:2]
            task = knowledge.shown.last_listed(
                work_names=review.names, until=review.day, task_kind=TaskKind.REVIEW
            )
            counted_days = [
                day for name in review.names for day in days_done.get(name, ())
            ]
            if task is None:
                counted_days.extend(days_finished.get(review.work_name, ()))
            if any(day.isocalendar()[:2] == week for day in counted_days):
                continue
            if task is not None:
                yield from cls._listed_review_pieces(review=review, task=task)
                continue
            bucket = (
                assumed_size_bucket
                if review.changed_line_count is None
                else scope.policy.size_bucket_holding(
                    changed_line_count=review.changed_line_count
                )
            )
            points = bucket.for_review().points
            correction = knowledge.correction_by_work_name.get(review.work_name)
            area_names = scope.areas_counted(
                judged_area_name=(
                    None if correction is None else correction.focus_area_name
                ),
                label=review.focus_area_name,
                work_name=review.work_name,
            )
            for area_name in area_names:
                yield CountedPiece(
                    done=WorkDone(
                        focus_area_name=area_name,
                        day=review.day,
                        points=points / len(area_names),
                        task_kind=TaskKind.REVIEW,
                    ),
                    origin=CountOrigin.REVIEW,
                    text=review.title,
                )

    @staticmethod
    def _listed_review_pieces(
        *, review: SentReview, task: ListedTask
    ) -> Iterator[CountedPiece]:
        """
        :param review: A review.
        :param task: The task of a list that asked for it.
        :return: Its points as listed, for each area.
        """
        for area_name, points in task.points_by_area.items():
            yield CountedPiece(
                done=WorkDone(
                    focus_area_name=area_name,
                    day=review.day,
                    points=points,
                    task_kind=TaskKind.REVIEW,
                ),
                origin=CountOrigin.REVIEW,
                text=review.title,
            )

    def pieces_by(self, *, counts: ShareCounts) -> tuple[CountedPiece, ...]:
        """
        :param counts: A way to count.
        :return: The work counted that way.
        """
        return self.own_time if counts is ShareCounts.MY_TIME else self.landed

    @property
    def work_done(self) -> tuple[WorkDone, ...]:
        """
        The work the shares are made of.
        """
        return tuple(piece.done for piece in self.pieces_by(counts=self.counts))

    def points_by_area(
        self, *, counts: ShareCounts, first_day: date, last_day: date
    ) -> Counter[str]:
        """
        :param counts: A way to count.
        :param first_day: The first day counted.
        :param last_day: The last day counted.
        :return: The points each area took on those days.
        """
        points: Counter[str] = Counter()
        for piece in self.pieces_by(counts=counts):
            if first_day <= piece.done.day <= last_day:
                points[piece.done.focus_area_name] += piece.done.points
        return points
