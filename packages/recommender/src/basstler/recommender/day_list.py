"""
The day's work as one object, which a terminal prints and other programs read as JSON.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, ConfigDict, TypeAdapter, computed_field

from basstler.github.repository import Repository
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel
from basstler.plan.model import ItemStatus
from basstler.plan.work_classification import HasWorkKind
from basstler.playbook.session_start import StepReport
from basstler.recommender.offers import WrittenOffer
from basstler.recommender.ranking_finding import RankingFinding
from basstler.recommender.ranking_origin import RankingOrigin
from basstler.recommender.work_task import OwnerStep

# %% one task of the day


class TaskReason(ValidatedJSONModel):
    """
    One reason a task is on the list.
    """

    text: str
    """
    The reason in words.
    """

    url: str | None
    """
    The page the reason is about, ``None`` when it is about none.
    """


class DayTask(
    HasWorkKind, ValidatedJSONModel, config=ConfigDict(use_attribute_docstrings=True)
):
    """
    One task of the day, with what its owner does next.
    """

    work: str
    """
    The work's name, which stays while its title changes: ``owner/repo:plan/item`` or,
    for an issue, ``owner/repo#12``.
    """

    title: str
    """
    What the work is.
    """

    repositories: tuple[Annotated[Repository, RepositoryFullName()], ...]
    """
    The repository holding the work, then each other one the task's texts name.
    """

    focus_areas: tuple[str, ...]
    """
    The areas the work serves.
    """

    owner_step: OwnerStep
    """
    What the owner does next, in a few words.
    """

    state: Literal[ItemStatus.NOT_STARTED, ItemStatus.IN_PROGRESS]
    """
    Whether the work was started.
    """

    size: str | None
    """
    The name of the policy's size bucket holding the work, ``None`` while it is not
    sized.
    """

    points: int | None
    """
    What the task counts towards the day's point budget, ``None`` while it is not sized.
    """

    reasons: tuple[TaskReason, ...]
    """
    Why the task is on the list, at least one.
    """

    offer: WrittenOffer
    """
    What takes the task up.
    """

    page_url: str
    """
    The page showing the work.
    """

    pull_request_url: str | None
    """
    The open pull request that is the task or that its plan item has, whichever state
    the task is in; ``None`` when there is none.
    """


# %% the day around its tasks


class AwaitingReview(ValidatedJSONModel):
    """
    The pull requests that wait for someone else's review.
    """

    count: int
    """
    How many wait.
    """

    limit: int
    """
    The most that may wait while new work starts.
    """


class DayFinding(RankingFinding):
    """
    Something the owner should fix for the policy to rank the day's work well.
    """

    work: str | None
    """
    The :attr:`DayTask.work` it is about, ``None`` when it is about no task.
    """


class EmptyQueue(StrEnum):
    """
    What is said of a day's queue that holds no task.
    """

    NOTHING_NEEDS_YOU = "Nothing needs you right now."
    """
    The ranking holds no task at all.
    """

    NO_SLOT_FILLED = "Nothing of this day fills a slot of the daily queue."
    """
    Tasks are ranked, and the day takes none of them.
    """

    EVERYTHING_PUT_OFF = "You put off everything that needs you right now."
    """
    Tasks are ranked, and their owner put off every one.
    """


# %% the day


class DayList(ValidatedJSONModel):
    """
    What one person does on one day, and what a reader has to know about the list.

    A new field, or a new value of one, keeps :attr:`schema_version`; a field removed or
    changed raises it.
    """

    ranked_at: AwareDatetime
    """
    When the work was ranked.
    """

    origin: RankingOrigin
    """
    For whom and from what it was ranked, what could not be read included.
    """

    point_budget: int
    """
    The most points :attr:`tasks` may add up to.
    """

    tasks: tuple[DayTask, ...]
    """
    The day's tasks, the one to do first leading.
    """

    next_tasks: tuple[DayTask, ...]
    """
    The tasks ranked first among those the day does not hold.
    """

    awaiting_review: AwaitingReview
    """
    The pull requests waiting for review, against the policy's limit.
    """

    waiting_count: int
    """
    How much work waits on someone else or is held by a blocker, :attr:`awaiting_review`
    included.
    """

    findings: tuple[DayFinding, ...]
    """
    What to fix about the policy and the tasks listed.
    """

    policy_notice: str | None
    """
    That the default policy ranked the work and how to replace it, ``None`` when the
    owner's own did.
    """

    schema_version: Literal[1] = 1
    """
    Which shape the list has.
    """

    @computed_field
    @property
    def day(self) -> date:
        """
        The day of :attr:`ranked_at` in its own zone, which is UTC on a published site.
        """
        return self.ranked_at.date()

    @computed_field
    @property
    def listed_points(self) -> int:
        """
        What the points of :attr:`tasks` add up to.
        """
        return sum(task.points or 0 for task in self.tasks)

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        """
        :return: The JSON schema of what :meth:`to_json` writes.
        """
        return TypeAdapter(cls).json_schema(mode="serialization")

    @property
    def text(self) -> str:
        """
        The day for a terminal: each task with why it needs the owner and what takes it
        up, without any character that does not print.
        """
        lines = self.opening_lines
        for position, task in enumerate(self.tasks, start=1):
            lines += [
                f"{position}. {task.title} ({task.repositories[0]})",
                *(f"   {reason.text}" for reason in task.reasons),
                f"   {task.offer.instruction}",
            ]
        lines += self.closing_lines
        return "\n".join(StepReport.printable(text=line) for line in lines)

    @property
    def closing_lines(self) -> list[str]:
        """
        What :attr:`text` says after the tasks.
        """
        return [finding.message for finding in self.findings if finding.work is None]

    @property
    def empty_queue(self) -> EmptyQueue:
        """
        Why a day without :attr:`tasks` holds none.
        """
        if self.next_tasks:
            return EmptyQueue.NO_SLOT_FILLED
        return EmptyQueue.NOTHING_NEEDS_YOU

    @property
    def opening_lines(self) -> list[str]:
        """
        What :attr:`text` says before the tasks, what could not be read included.
        """
        lines = [
            f"Ranked {self.ranked_at:%Y-%m-%d %H:%M %Z}. Tasks for the day: "
            f"{len(self.tasks)}, {self.listed_points} of {self.point_budget} points."
        ]
        if self.policy_notice:
            lines.append(self.policy_notice)
        if not self.tasks:
            lines.append(self.empty_queue)
        return lines + [unread.notice for unread in self.origin.unread]
