"""
The tasks of the owner's lists that were seen finished, which count as what they did.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.noted_work import CountedPiece, CountOrigin
from basstler.recommender.observations import ObservationCertainty, ObservedWork
from basstler.recommender.outside_work import OutsideWorkState
from basstler.recommender.private_inputs import SetAsideReason, WorkStep
from basstler.recommender.shown_days import ListedTask
from basstler.recommender.work_task import TaskKind

# %% one of them


@dataclass(frozen=True, kw_only=True)
class ListedFinish:
    """
    A task of a kept list whose work was seen finished.
    """

    task: ListedTask
    """
    The task as it was listed.
    """

    work: ObservedWork
    """
    What was seen of its work.
    """

    day: date
    """
    The day it was finished.
    """

    @property
    def pieces(self) -> Iterator[CountedPiece]:
        """
        Its points for each area.
        """
        return self.task.pieces_done(
            day=self.day, origin=CountOrigin.LISTED, text=self.work.title
        )


# %% all of them


@dataclass(frozen=True, kw_only=True)
class ListedFinishes:
    """
    Every task of a kept list whose work was seen finished and that nothing else counts.
    """

    knowledge: OwnerKnowledge
    """
    What the owner's private inputs say.
    """

    @cached_property
    def finishes(self) -> tuple[ListedFinish, ...]:
        """
        Each task once.
        """
        finish_by_task_name: dict[str, ListedFinish] = {}
        for work in self.knowledge.observations.works:
            day = self._day_finished(work=work)
            if day is None or self._was_given_up_before(day=day, work=work):
                continue
            task = self.knowledge.shown.last_listed(work_names=work.names, until=day)
            if task is None or self._is_counted_already(task=task, work=work):
                continue
            finish_by_task_name.setdefault(
                task.work_name, ListedFinish(task=task, work=work, day=day)
            )
        return tuple(finish_by_task_name.values())

    def _day_finished(self, *, work: ObservedWork) -> date | None:
        """
        :param work: What was seen of a piece of work.
        :return: The day it was merged, closed or done, ``None`` while nothing shows it,
            when it is over for certain without being done, or when the owner said since
            that it is still open.
        """
        seen = work.pull_request
        if seen is not None and seen.merged_on is not None:
            return seen.merged_on
        end = self.knowledge.aims.end_of(work_name=work.work_name)
        if end is None or end.state in (
            SetAsideReason.HANDED_OVER,
            SetAsideReason.DEFERRED,
        ):
            return None
        if end.certainty is ObservationCertainty.LIKELY:
            is_closed = seen is not None and not seen.is_open
            return end.seen_at if is_closed else None
        return None if end.state is SetAsideReason.SUPERSEDED else end.seen_at

    def _was_given_up_before(self, *, day: date, work: ObservedWork) -> bool:
        """
        :param day: The day it was finished.
        :param work: What was seen of a piece of work.
        :return: Whether the owner dropped it or somebody else took it over earlier; when
            nothing says since when, it is taken to be earlier.
        """
        if work.set_aside_on is not None and work.set_aside_on < day:
            return True
        for name in work.names:
            not_needed = self.knowledge.not_needed_by_work_name.get(name)
            if not_needed is not None and not_needed.day < day:
                return True
            outside = self.knowledge.outside_works.by_work_name.get(name)
            if outside is not None and outside.state is OutsideWorkState.HANDED_OVER:
                return True
            correction = self.knowledge.correction_by_work_name.get(name)
            if (
                correction is None
                or correction.set_aside is None
                or correction.set_aside.reason.is_done
            ):
                continue
            dropped_on = self.knowledge.page_answers.last_day_dropped(work_name=name)
            if dropped_on is None or dropped_on < day:
                return True
        return False

    def _is_counted_already(self, *, task: ListedTask, work: ObservedWork) -> bool:
        """
        :param task: A task as it was listed.
        :param work: What was seen of its work.
        :return: Whether the owner said that it is done, or its review was seen on
            GitHub.
        """
        log = self.knowledge.work_log
        if task.task_kind is TaskKind.REVIEW and any(
            review.work_name in work.names
            for review in self.knowledge.observations.sent_reviews
        ):
            return True
        return any(
            name in log.finished_day_by_work_name
            or WorkStep(work_name=name, task_kind=task.task_kind)
            in log.last_day_by_step
            for name in work.names
        )

    @property
    def days_by_work_name(self) -> dict[str, tuple[date, ...]]:
        """
        The day each of :attr:`finishes` was finished, by every name of its work.
        """
        return {
            name: (finish.day,)
            for finish in self.finishes
            for name in finish.work.names
        }
