"""
The ways the owner's priority policy can break a rule the ranking relies on.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from krrood.exceptions import DataclassException

from basstler.plan.model import ManifestKey
from basstler.plan.work_classification import WorkKind
from basstler.recommender.weekly_pace import WeeklyPace
from basstler.recommender.wording import CountedNoun, DueDay

# %% the violations


class PolicyViolation(DataclassException, ValueError, ABC):
    """
    Raised when the policy file breaks a rule its schema alone does not state.
    """


@dataclass(kw_only=True)
class IncompleteKindOrder(PolicyViolation):
    """
    Raised when the kind order does not name every item kind exactly once.
    """

    kind_order: tuple[WorkKind, ...]
    """
    The kind order as the file lists it.
    """

    def error_message(self) -> str:
        return f"the kind order names {', '.join(self.kind_order)}"

    def suggest_correction(self) -> str:
        return f"list each of {', '.join(WorkKind)} once, the one ranked first leading"


@dataclass(kw_only=True)
class RepeatedName(PolicyViolation):
    """
    Raised when two entries of one list share the name the list tells them apart by.
    """

    names: tuple[str, ...]
    """
    Every name more than one entry carries.
    """

    def error_message(self) -> str:
        return f"named more than once: {', '.join(self.names)}"

    def suggest_correction(self) -> str:
        return "merge the entries sharing a name into one, or rename one of them"


@dataclass(kw_only=True)
class OwnerNotAddressed(PolicyViolation):
    """
    Raised when a text for the owner's page speaks of them as of somebody else.
    """

    text: str
    """
    The text as read.
    """

    def error_message(self) -> str:
        return f"the page shows this to its owner, whom it calls 'the owner': {self.text!r}"

    def suggest_correction(self) -> str:
        return "write 'you' and 'your' instead"


@dataclass(kw_only=True)
class SharesOverWhole(PolicyViolation):
    """
    Raised when the weekly targets ask for more than all of a week's points.
    """

    total_share: float
    """
    What the targets' shares add up to.
    """

    def error_message(self) -> str:
        return f"the weekly targets' shares add up to {self.total_share}, more than 1"

    def suggest_correction(self) -> str:
        return "lower the shares until they add up to 1 at most"


@dataclass(kw_only=True)
class LeastShareOverMost(PolicyViolation):
    """
    Raised when a weekly target asks for more of the week than it allows.
    """

    focus_area_name: str
    """
    The focus area the target is of.
    """

    least_share: float
    """
    The least share of the week the target asks for.
    """

    most_share: float
    """
    The most share of the week the target allows.
    """

    def error_message(self) -> str:
        return (
            f"{self.focus_area_name} takes at least {self.least_share} of the week and "
            f"at most {self.most_share}"
        )

    def suggest_correction(self) -> str:
        return (
            "lower least_point_share_of_the_week or raise most_point_share_of_the_week"
        )


@dataclass(kw_only=True)
class WeeklyTargetWithoutShare(PolicyViolation):
    """
    Raised when a weekly target sets neither a least nor a most share, so it asks for
    nothing.
    """

    focus_area_name: str
    """
    The focus area the target is of.
    """

    def error_message(self) -> str:
        return f"the weekly target of {self.focus_area_name} sets no share"

    def suggest_correction(self) -> str:
        return (
            "set least_point_share_of_the_week, most_point_share_of_the_week or both, "
            "or remove the target"
        )


@dataclass(kw_only=True)
class SizeBucketsOutOfOrder(PolicyViolation):
    """
    Raised when a size bucket other than the last does not end above the one before it.
    """

    most_changed_lines: tuple[int | None, ...]
    """
    Where each bucket but the last ends, in the file's order; ``None`` for one that does
    not end.
    """

    def error_message(self) -> str:
        bounds = ", ".join(str(bound) for bound in self.most_changed_lines)
        return f"the size buckets end at {bounds}, not each above the one before"

    def suggest_correction(self) -> str:
        return (
            "list the buckets smallest first, each but the last with a "
            "most_changed_lines above the one before"
        )


@dataclass(kw_only=True)
class SizePointsNotRising(PolicyViolation):
    """
    Raised when a size bucket counts no more points than the one before it.
    """

    points: tuple[int, ...]
    """
    The points of each bucket, in the file's order.
    """

    def error_message(self) -> str:
        points = ", ".join(str(bucket_points) for bucket_points in self.points)
        return (
            f"the size buckets count {points} points, not each more than the one before"
        )

    def suggest_correction(self) -> str:
        return "give each bucket more points than the one before it"


@dataclass(kw_only=True)
class SizeWithoutBucket(PolicyViolation):
    """
    Raised when the last size bucket ends, so the largest changes fall in none.
    """

    largest_bucket_name: str
    """
    The name of the last bucket, which ends.
    """

    def error_message(self) -> str:
        return f"the last size bucket, {self.largest_bucket_name}, ends"

    def suggest_correction(self) -> str:
        return f"leave most_changed_lines out of {self.largest_bucket_name}"


@dataclass(kw_only=True)
class EmptyWorkMatcher(PolicyViolation):
    """
    Raised when a work matcher names no repository, path, label or keyword, so it
    matches no work.
    """

    def error_message(self) -> str:
        return "a work matcher names no repository, path pattern, label or keyword"

    def suggest_correction(self) -> str:
        return (
            "give it a repository, path pattern, label or keyword, or remove its owner"
        )


@dataclass(kw_only=True)
class UndeclaredFocusArea(PolicyViolation):
    """
    Raised when an entry, such as a weekly target or a topic, names a focus area the
    policy's own ``focus_areas`` do not declare.
    """

    focus_area_names: tuple[str, ...]
    """
    The area names the policy does not declare.
    """

    declared_area_names: tuple[str, ...]
    """
    The names of the areas the policy declares.
    """

    def error_message(self) -> str:
        return (
            "focus areas are named that the policy does not declare: "
            f"{', '.join(self.focus_area_names)}"
        )

    def suggest_correction(self) -> str:
        declared = ", ".join(self.declared_area_names) or "none so far"
        return (
            f"name one of the policy's focus areas ({declared}), or declare the area "
            "under focus_areas"
        )


# %% a private input that names nothing


@dataclass(kw_only=True)
class MalformedWorkReference(PolicyViolation):
    """
    Raised when a private input names its work in a form that names none.
    """

    text: str
    """
    The name as the file writes it.
    """

    def error_message(self) -> str:
        return f"{self.text!r} names no plan item, plan, issue or work of your own"

    def suggest_correction(self) -> str:
        return (
            "write a plan item as owner/repository:plan/item, a plan as "
            "owner/repository:plan, an issue as owner/repository#12 and work no plan "
            "holds as extra:name"
        )


@dataclass(kw_only=True)
class MalformedPageDocumentPath(PolicyViolation):
    """
    Raised when a document is named that the page cannot hold.
    """

    text: str
    """
    The name as the file writes it.
    """

    def error_message(self) -> str:
        return f"{self.text!r} names no document of the page"

    def suggest_correction(self) -> str:
        return (
            "write the collection and the document's name, such as needs/lost-key; the "
            "name holds only ASCII letters, digits and _ - . ~ : @ +"
        )


@dataclass(kw_only=True)
class PreferenceMatchesNothing(PolicyViolation):
    """
    Raised when a preference names no plan and no focus area, so it moves no work.
    """

    text: str
    """
    The preference in the owner's words.
    """

    def error_message(self) -> str:
        return f"the preference {self.text!r} names no plan and no focus area"

    def suggest_correction(self) -> str:
        return "name what it is about under plans or focus_area_names"


@dataclass(kw_only=True)
class HoldsNothing(PolicyViolation):
    """
    Raised when an answer owed elsewhere holds no goal and no work.
    """

    until: str
    """
    What the work would wait for.
    """

    def error_message(self) -> str:
        return f"nothing is named that is held until {self.until}"

    def suggest_correction(self) -> str:
        return "name a goal under goal or pieces of work under works"


@dataclass(kw_only=True)
class HeldGoalNotFound(DataclassException, LookupError):
    """
    Raised when a goal is to be held that no file has, so its work would still be
    listed.
    """

    goal_identifiers: tuple[str, ...]
    """
    The goals named.
    """

    def error_message(self) -> str:
        return f"held, but no goal: {', '.join(self.goal_identifiers)}"

    def suggest_correction(self) -> str:
        return "name each goal by its id in goals.json"


@dataclass(kw_only=True)
class UndeclaredSizeBucket(PolicyViolation, ABC):
    """
    Raised when something puts work in a size bucket the policy does not have.
    """

    work_name: str
    """
    The work, as the owner's files name it.
    """

    size_bucket_name: str
    """
    The bucket that is named.
    """

    declared_bucket_names: tuple[str, ...]
    """
    The names of the policy's size buckets.
    """


@dataclass(kw_only=True)
class CorrectionNamesNoSizeBucket(UndeclaredSizeBucket):
    """
    Raised when a correction puts work in a size bucket the policy does not have.
    """

    def error_message(self) -> str:
        return (
            f"the correction of {self.work_name} names the size bucket "
            f"{self.size_bucket_name!r}, which the policy does not have"
        )

    def suggest_correction(self) -> str:
        return f"name one of {', '.join(self.declared_bucket_names)}"


@dataclass(kw_only=True)
class RankingNamesNoSizeBucket(UndeclaredSizeBucket):
    """
    Raised when the ranking a list is made from puts work in a size bucket the policy
    does not have.
    """

    def error_message(self) -> str:
        return (
            f"the ranking puts {self.work_name} in the size bucket "
            f"{self.size_bucket_name!r}, and the policy only has "
            f"{', '.join(self.declared_bucket_names)}"
        )

    def suggest_correction(self) -> str:
        return "declare the size buckets of the policy the ranking was built with"


@dataclass(kw_only=True)
class WorkComparedWithItself(PolicyViolation):
    """
    Raised when a comparison names one piece of work twice.
    """

    work_name: str
    """
    The work, as the comparison names the preferred one.
    """

    def error_message(self) -> str:
        return f"{self.work_name} is compared with itself"

    def suggest_correction(self) -> str:
        return "name the two pieces of work the question shows"


# %% what a ranked task lacks


@dataclass(kw_only=True)
class ItemLacksRankingKey(DataclassException):
    """
    Raised as a finding when a plan item sets no value for a key the ranking compares.
    """

    item_identifier: str
    """
    The item's effective id.
    """

    key: ManifestKey
    """
    The key the item leaves out.
    """

    accepted_values: tuple[str, ...]
    """
    The values the key takes.
    """

    def error_message(self) -> str:
        return (
            f"{self.item_identifier!r} has no {self.key.key}, so it ranks after every "
            "task that has one"
        )

    def suggest_correction(self) -> str:
        return (
            f"set {self.key.key} in plan.yaml to one of "
            f"{', '.join(self.accepted_values)}"
        )


@dataclass(kw_only=True)
class ItemServesNoFocusArea(DataclassException):
    """
    Raised as a finding when neither a plan item nor its plan names a focus area while
    the policy declares some.
    """

    item_identifier: str
    """
    The item's effective id.
    """

    focus_area_names: tuple[str, ...]
    """
    The areas the policy declares.
    """

    def error_message(self) -> str:
        return (
            f"{self.item_identifier!r} serves no focus area, so no area's share of the "
            "day counts it"
        )

    def suggest_correction(self) -> str:
        return (
            "set focus in plan.yaml, on the item or its plan, to one of "
            f"{', '.join(self.focus_area_names)}"
        )


@dataclass(kw_only=True)
class TaskExceedsPointBudgetOfTheDay(DataclassException):
    """
    Raised as a finding when one task counts more points than a whole day's budget.
    """

    points: int
    """
    The points the task counts.
    """

    maximum_point_budget_for_the_day: int
    """
    The most points the policy lets one day's tasks add up to.
    """

    def error_message(self) -> str:
        return (
            f"it counts {self.points} points, more than the day's budget of "
            f"{self.maximum_point_budget_for_the_day}"
        )

    def suggest_correction(self) -> str:
        return (
            "split it into smaller items, or raise maximum_point_budget_for_the_day "
            "in the priority policy"
        )


# %% what a day's list has to say


@dataclass(kw_only=True)
class HasDeadline(DataclassException, ABC):
    """
    A finding about work with a deadline.
    """

    deadline: date
    """
    The last day the work is of use.
    """

    day: date
    """
    The day it was found on.
    """

    @property
    def due_text(self) -> str:
        """
        When the work is due, as seen from :attr:`day`.
        """
        return DueDay(deadline=self.deadline, day=self.day).text

    @property
    def plain_due_text(self) -> str:
        """
        :attr:`due_text` with the day as a reader names it.
        """
        return DueDay(deadline=self.deadline, day=self.day).plain_text


@dataclass(kw_only=True)
class DeadlinePassed(HasDeadline):
    """
    Raised as a finding when work that may be listed is past its deadline.
    """

    title: str
    """
    The work's title.
    """

    def error_message(self) -> str:
        return f"{self.title!r} {self.due_text}"

    def suggest_correction(self) -> str:
        return "correct its deadline, or set it aside if it is of no use any more"


@dataclass(kw_only=True)
class DatedWorkNotListed(HasDeadline):
    """
    Raised as a finding when work whose deadline is near is ready and not on the list.
    """

    title: str
    """
    The work's title.
    """

    reason: StrEnum
    """
    Why it is not on the list.
    """

    def error_message(self) -> str:
        return f"{self.title!r} {self.due_text}, and is not listed: {self.reason}"

    def suggest_correction(self) -> str:
        return "do it before what is listed, move its deadline, or set it aside"


@dataclass(kw_only=True)
class DatedWorkNotReady(HasDeadline):
    """
    Raised as a finding when a correction gives a deadline to work that is not among
    what can be done now.
    """

    work_name: str
    """
    The work as the corrections name it.
    """

    def error_message(self) -> str:
        return f"{self.work_name} {self.due_text}, and is not ready"

    def suggest_correction(self) -> str:
        return (
            "do first what it waits for; correct its name if it is misspelt, or remove "
            "the correction if it is done"
        )


@dataclass(kw_only=True)
class OnlyCappedAreasReady(DataclassException):
    """
    Raised as a finding when the day has room left and all work ready to fill it is in
    areas without room this week.
    """

    focus_area_names: tuple[str, ...]
    """
    The areas the work is in.
    """

    def error_message(self) -> str:
        return (
            "the only work left that is ready would take "
            f"{', '.join(self.focus_area_names)} past the most of the week it may take"
        )

    def suggest_correction(self) -> str:
        return (
            "make work ready in another area, stop for the day, or raise the area's "
            "most_point_share_of_the_week"
        )


@dataclass(kw_only=True)
class TaskExceedsMostShare(DataclassException):
    """
    Raised as a finding when one task counts more points than its area may take in a
    whole week, so it is never listed.
    """

    title: str
    """
    The task's title.
    """

    points: int
    """
    The points the task counts.
    """

    most_points: float
    """
    The most points its area takes in a week.
    """

    def error_message(self) -> str:
        return (
            f"{self.title!r} counts {self.points} points, more than the "
            f"{self.most_points:g} its area may take in a week"
        )

    def suggest_correction(self) -> str:
        return "split it, or raise the area's most_point_share_of_the_week"


@dataclass(kw_only=True)
class WorkWithoutFocusArea(DataclassException):
    """
    Raised as a finding when work that may be listed counts for no focus area.
    """

    task_count: int
    """
    How many tasks count for none.
    """

    def error_message(self) -> str:
        counted_tasks = CountedNoun(count=self.task_count, singular="task").text
        return (
            f"{counted_tasks} without a focus area: no most share holds such work "
            "back, whatever it is about, and no least share brings it forward"
        )

    def suggest_correction(self) -> str:
        return "give each a focus_area_name in the corrections"


@dataclass(kw_only=True)
class ProblemsNotDescribed(DataclassException):
    """
    Raised as a finding when benefit judgements name problems nothing describes.
    """

    problem_ids: tuple[str, ...]
    """
    The problems' names, as the judgements give them.
    """

    def error_message(self) -> str:
        return (
            f"no problem is described as {', '.join(self.problem_ids)}, so nothing "
            "shows when you met it"
        )

    def suggest_correction(self) -> str:
        return "describe it among the problems, or correct the name"


@dataclass(kw_only=True)
class WeekBelowPlan(DataclassException):
    """
    Raised as a finding when a finished week held fewer points than planned, so its
    areas' real shares differ from the planned ones.
    """

    monday: date
    """
    The week's first day.
    """

    points_by_area: dict[str, int]
    """
    The points each focus area took, at least one point in all.
    """

    planned_points: int
    """
    The points the week was planned to hold.
    """

    def error_message(self) -> str:
        done_points = sum(self.points_by_area.values())
        shares = ", ".join(
            f"{area_name} {points / done_points:.0%}"
            for area_name, points in self.points_by_area.items()
        )
        return (
            f"in the week of {self.monday} {done_points} of {self.planned_points} "
            f"planned points were done; of those, the real shares were {shares}"
        )

    def suggest_correction(self) -> str:
        return (
            "plan fewer working days or a smaller budget if weeks keep holding less "
            "than planned"
        )


@dataclass(kw_only=True)
class NoWorkLogged(DataclassException):
    """
    Raised as a finding when no work done is known, so no weekly rule holds.
    """

    file_name: str
    """
    The file work done is logged in.
    """

    def error_message(self) -> str:
        return (
            f"{self.file_name} holds no work done so far, so every day counts as the "
            "week's first: no share holds over the week and no area is seen to wait"
        )

    def suggest_correction(self) -> str:
        return 'press "I did it" on the page when work of the list is over'


@dataclass(kw_only=True)
class WorkLogOutdated(DataclassException):
    """
    Raised as a finding when no work was logged for several working days, so the shares
    count points that may be long out of date.
    """

    file_name: str
    """
    The file work done is logged in.
    """

    last_day: date
    """
    The last day it holds work of.
    """

    day: date
    """
    The day the list is for.
    """

    def error_message(self) -> str:
        return (
            f"the last work in {self.file_name} is of {self.last_day}, so on "
            f"{self.day} the shares may miss work done since"
        )

    def suggest_correction(self) -> str:
        return 'press "I did it" on the page for what was done since'


@dataclass(kw_only=True)
class WorkLoggedLater(DataclassException):
    """
    Raised as a finding when work is logged for days after the one listed, which counts
    for no share yet.
    """

    file_name: str
    """
    The file work done is logged in.
    """

    days: tuple[date, ...]
    """
    Those days, the earliest first.
    """

    day: date
    """
    The day the list is for.
    """

    def error_message(self) -> str:
        days = ", ".join(day.isoformat() for day in self.days)
        return (
            f"{self.file_name} holds work of {days}, after the day listed, {self.day}; "
            "it counts for no share"
        )

    def suggest_correction(self) -> str:
        return "correct the day if it is mistyped"


@dataclass(kw_only=True)
class MissesLeastShare(DataclassException, ABC):
    """
    Raised as a finding about an area below its least share of a week.
    """

    focus_area_name: str
    """
    The area.
    """


@dataclass(kw_only=True)
class LeastShareMissedLastWeek(MissesLeastShare):
    """
    Raised as a finding when an area ended the week before below its least share.
    """

    monday: date
    """
    That week's first day.
    """

    done_points: int
    """
    The points it took.
    """

    least_points: float
    """
    The points its least share is.
    """

    def error_message(self) -> str:
        return (
            f"in the week of {self.monday} {self.focus_area_name} took "
            f"{self.done_points} of the {self.least_points:g} points of its least share"
        )

    def suggest_correction(self) -> str:
        return (
            "start this week with its work, or lower its least_point_share_of_the_week"
        )


@dataclass(kw_only=True)
class LeastShareOutOfReach(MissesLeastShare):
    """
    Raised as a finding when the work known to be useful and ready for an area counts
    fewer points than the area misses of its least share of the week.
    """

    missing_points: float
    """
    The points it misses before the day's list.
    """

    ready_points: int
    """
    The points of its ready work known to be useful, listed or not.
    """

    unjudged_task_count: int
    """
    How many of its ready tasks nobody judged useful or useless.
    """

    waiting_task_count: int
    """
    How many of its tasks wait on someone else.
    """

    waiting_without_area_count: int
    """
    How many more tasks wait that may be its own, as nothing says whose they are.
    """

    set_aside_task_count: int
    """
    How many of its tasks the owner set aside.
    """

    def error_message(self) -> str:
        return (
            f"{self.focus_area_name} misses {self.missing_points:g} points of its least "
            f"share of the week, and its useful work that is ready counts "
            f"{self.ready_points}; of its other work {self.unjudged_task_count} ready "
            f"but not judged, {self.waiting_task_count} waiting on someone else and "
            f"{self.set_aside_task_count} set aside, and "
            f"{self.waiting_without_area_count} waiting of an unknown area"
        )

    def suggest_correction(self) -> str:
        return "judge whom its ready work helps, or make useful work of it ready"


@dataclass(kw_only=True)
class LeastShareNotServed(MissesLeastShare):
    """
    Raised as a finding when a day's list leaves out useful work that is ready for an
    area, and gives the area less than it needs a day to reach its least share.
    """

    missing_points: float
    """
    The points it misses before the day's list.
    """

    listed_points: int
    """
    The points the list gives it.
    """

    ready_points: int
    """
    The points of its useful work left out.
    """

    reason: StrEnum
    """
    Why no more of it is listed.
    """

    def error_message(self) -> str:
        return (
            f"{self.focus_area_name} misses {self.missing_points:g} points of its least "
            f"share of the week and the list gives it {self.listed_points}, with "
            f"{self.ready_points} more ready: {self.reason}"
        )

    def suggest_correction(self) -> str:
        return (
            "do its work before what is listed, split what does not fit, or lower its "
            "least_point_share_of_the_week"
        )


# %% inputs about nothing on hand


@dataclass(kw_only=True)
class ReferencesNotReady(DataclassException):
    """
    Raised as a finding when a private file names work or plans that nothing ready
    belongs to, so what it says of them counts for nothing.
    """

    file_name: str
    """
    The file.
    """

    names: tuple[str, ...]
    """
    The names, as the file writes them.
    """

    def error_message(self) -> str:
        return (
            f"{self.file_name} names what is not in the ranking: "
            f"{', '.join(self.names)}"
        )

    def suggest_correction(self) -> str:
        return "correct a name that is misspelt; the others are done or not ready yet"


@dataclass(kw_only=True)
class JudgementsMayKnowOutcome(DataclassException):
    """
    Raised as a finding when orders of recorded work are compared with judgements that
    may have been made knowing how the work went.
    """

    work_names: tuple[str, ...]
    """
    The work judged so.
    """

    def error_message(self) -> str:
        return (
            f"the benefit of {', '.join(self.work_names)} may have been judged after "
            "the work began, which favours the orders using it"
        )

    def suggest_correction(self) -> str:
        return (
            "judge it anew from the text before the work began alone, and say "
            "so with judged_from"
        )


@dataclass(kw_only=True)
class AnswersToNoQuestion(DataclassException):
    """
    Raised as a finding when comparisons are about pairs that were never drawn, which no
    score counts.
    """

    file_name: str
    """
    The file holding the comparisons.
    """

    pair_names: tuple[str, ...]
    """
    Each such comparison, as the file names its work.
    """

    def error_message(self) -> str:
        return (
            f"{self.file_name} answers no question that was drawn with "
            f"{'; '.join(self.pair_names)}"
        )

    def suggest_correction(self) -> str:
        return "copy both names from the question, or remove the answer"


@dataclass(kw_only=True)
class UnknownPrivateFiles(DataclassException):
    """
    Raised as a finding when the private folder holds files nothing reads, such as one
    whose name is misspelt.
    """

    file_names: tuple[str, ...]
    """
    The files.
    """

    known_file_names: tuple[str, ...]
    """
    The files that are read.
    """

    def error_message(self) -> str:
        return f"nothing reads {', '.join(self.file_names)} in the private folder"

    def suggest_correction(self) -> str:
        return (
            f"name an input one of {', '.join(self.known_file_names)}, and keep "
            "anything else in another folder"
        )


@dataclass(kw_only=True)
class RankingOutdated(DataclassException):
    """
    Raised as a finding when the ranking a list is made from is older than the longest
    time between two lists.
    """

    built_on: date
    """
    The day the ranking was built.
    """

    day: date
    """
    The day the list is for.
    """

    def error_message(self) -> str:
        age = CountedNoun(count=(self.day - self.built_on).days, singular="day").text
        return (
            f"the ranking was built on {self.built_on}, {age} before the day listed, "
            "so work may have ended or become ready since"
        )

    def suggest_correction(self) -> str:
        return "use the ranking of the newest site build"


@dataclass(kw_only=True)
class SettingFitsNoTarget(DataclassException):
    """
    Raised as a finding when a share the owner chose cannot be applied, because the
    policy does not say which one of its areas it is about.
    """

    setting_name: str
    """
    The setting.
    """

    def error_message(self) -> str:
        return f"the policy leaves open which area {self.setting_name} is about"

    def suggest_correction(self) -> str:
        return (
            "give one area alone a most share, and one a larger least share than every "
            "other"
        )


@dataclass(kw_only=True)
class ScopeNotApplied(DataclassException):
    """
    Raised as a finding when what the owner lets count towards an area cannot be told,
    so the area the private inputs give still counts.
    """

    setting_name: str
    """
    The setting.
    """

    value: str
    """
    The chosen value.
    """

    missing: str
    """
    What there is not.
    """

    def error_message(self) -> str:
        return f"{self.setting_name} {self.value!r} is not applied: {self.missing}"

    def suggest_correction(self) -> str:
        return "add it, or choose another value"


@dataclass(kw_only=True)
class TooLittleWriting(DataclassException):
    """
    Raised as a finding when less of the week's work for the PhD is reading, writing or
    experiments than the owner chose.
    """

    focus_area_name: str
    """
    The PhD's area.
    """

    counting_points: float
    """
    The area's points of the week, done and planned, that are such work.
    """

    all_points: float
    """
    All of the area's points of the week, done and planned.
    """

    def error_message(self) -> str:
        return (
            f"{self.counting_points:g} of this week's {self.all_points:g} points for "
            f"{self.focus_area_name} are reading, writing or experiments, less than half"
        )

    def suggest_correction(self) -> str:
        return "list something to read, write or try"


# %% what the owner aims at


@dataclass(kw_only=True)
class GoalFinding(DataclassException):
    """
    Something the owner should know about a result they want by a day.
    """

    title: str
    """
    What is wanted, in plain words.
    """


@dataclass(kw_only=True)
class GoalPaceFinding(GoalFinding):
    """
    What is open of a goal, held against the pace of the last weeks and the planned one.
    """

    deadline: date
    """
    The last day.
    """

    open_points: int
    """
    The points still open.
    """

    points_due_earlier: int
    """
    The open points of the area's goals that are due before it.
    """

    measured_pace: WeeklyPace | None
    """
    The points a week its area really finished lately, ``None`` when nobody knows.
    """

    points_that_fit: int | None
    """
    The points the days left hold after :attr:`points_due_earlier` at
    :attr:`measured_pace`, ``None`` without it.
    """

    planned_pace: float
    """
    The points a week planned for its area.
    """

    points_that_fit_as_planned: int
    """
    The points they hold after those at :attr:`planned_pace`.
    """

    @property
    def standing_text(self) -> str:
        """
        What is open and what fits at both paces, without a stop.
        """
        earlier = (
            f", after {self.points_due_earlier} due earlier"
            if self.points_due_earlier > 0
            else ""
        )
        open_text = f"{self.open_points} points are open{earlier}"
        planned = (
            f"at your planned pace ({self.planned_pace:g} points a week) about "
            f"{self.points_that_fit_as_planned}"
        )
        if self.measured_pace is None:
            return (
                f"{open_text}; the pace of your last weeks is not known; {planned} fit"
            )
        return (
            f"{open_text}; at the pace of your last weeks ({self.measured_pace.text}) "
            f"about {self.points_that_fit} fit; {planned}"
        )

    def suggest_correction(self) -> str:
        return "take work out of it, move its last day, or give its area more days"


@dataclass(kw_only=True)
class GoalNoLongerFits(GoalPaceFinding):
    """
    There is more open work than even the planned pace gets done in time.
    """

    def error_message(self) -> str:
        return (
            f"{self.title} no longer fits before {self.deadline.isoformat()}: "
            f"{self.standing_text}"
        )


@dataclass(kw_only=True)
class GoalFitsPlannedPaceOnly(GoalPaceFinding):
    """
    The open work fits as planned, and does not at the pace of the last weeks.
    """

    def error_message(self) -> str:
        return (
            f"{self.title} is ready by {self.deadline.isoformat()} only if you go faster "
            f"than lately: {self.standing_text}"
        )


@dataclass(kw_only=True)
class GoalPaceNotKnown(GoalPaceFinding):
    """
    Too few of the last weeks finished work of its area to say whether it fits.
    """

    def error_message(self) -> str:
        return (
            f"nobody knows whether {self.title} is ready by {self.deadline.isoformat()}: "
            f"{self.standing_text}"
        )

    def suggest_correction(self) -> str:
        """
        Finished work tells the pace, which taking work out of the goal does not.
        """
        return "gather the state of the work again once more of it is finished"


@dataclass(kw_only=True)
class GoalWaitsForOtherWork(GoalFinding):
    """
    Work is open and none of it can be done today.
    """

    def error_message(self) -> str:
        return f"no step of {self.title} can be done today"

    def suggest_correction(self) -> str:
        return "see what its open work waits for"


@dataclass(kw_only=True)
class GoalPiecesNotFound(GoalFinding):
    """
    Nothing could be found of some of the work, so whether it fits is not known.
    """

    piece_count: int
    """
    How many pieces were not found.
    """

    def error_message(self) -> str:
        pieces = CountedNoun(count=self.piece_count, singular="piece").text
        return f"{pieces} of {self.title} could not be found"

    def suggest_correction(self) -> str:
        return "correct their names in the goal, or gather the state of the work again"


@dataclass(kw_only=True)
class IdeasFillDay(DataclassException):
    """
    The day is given to new ideas because nothing else can be done.
    """

    def error_message(self) -> str:
        return (
            "nothing you aim at and nothing you began can be done today, so the list "
            "holds new ideas"
        )

    def suggest_correction(self) -> str:
        return "aim one of them at a result and a day, or see what your begun work waits for"


# %% the private folder


@dataclass(kw_only=True)
class PageExportMissing(DataclassException, NotADirectoryError):
    """
    Raised when there is no folder of the page's documents where one is named, which
    would otherwise read as a page nobody answered.
    """

    folder: Path
    """
    The folder as named.
    """

    def error_message(self) -> str:
        return f"{self.folder.as_posix()} is no folder"

    def suggest_correction(self) -> str:
        return "copy the page's documents there, one file per document"


@dataclass(kw_only=True)
class PageExportUnreadable(DataclassException, ValueError):
    """
    Raised when files of the exported page break off before their end.
    """

    folder: Path
    """
    The folder of the export.
    """

    file_names: tuple[str, ...]
    """
    Each such file, relative to the folder.
    """

    def error_message(self) -> str:
        return (
            f"these files in {self.folder.as_posix()} are not whole: "
            f"{', '.join(self.file_names)}; nothing was written"
        )

    def suggest_correction(self) -> str:
        return "copy these documents from the page again, then run the command again"


@dataclass(kw_only=True)
class PageExportIncomplete(DataclassException, ValueError):
    """
    Raised when an export is not known to hold every document of the page, since an
    answer it lacks would go unnoticed.
    """

    folder: Path
    """
    The folder of the export.
    """

    missing: tuple[str, ...]
    """
    What speaks against it.
    """

    def error_message(self) -> str:
        return (
            f"{self.folder.as_posix()} is not known to hold the whole page: "
            f"{'; '.join(self.missing)}; nothing was written"
        )

    def suggest_correction(self) -> str:
        return (
            "copy every page of each collection until nextCursor is empty, and write "
            'export.json: {"collections": {"needs": {"documents": 3, "nextCursor": '
            "null}, …}} with every collection, an empty one included"
        )


@dataclass(kw_only=True)
class AnswerWouldBeOverwritten(DataclassException, ValueError):
    """
    Raised when a morning's documents hold one that only the owner writes.
    """

    document_names: tuple[str, ...]
    """
    The documents, as the database names them.
    """

    def error_message(self) -> str:
        return f"the owner writes {', '.join(self.document_names)}, not a morning's run"

    def suggest_correction(self) -> str:
        return "write only documents of the collections that are made for the page"


@dataclass(kw_only=True)
class EditionOverExport(DataclassException, ValueError):
    """
    Raised when the page's new documents would replace the export they are compared
    with.
    """

    folder: Path
    """
    The folder.
    """

    def error_message(self) -> str:
        return f"{self.folder.as_posix()} holds the exported page"

    def suggest_correction(self) -> str:
        return "choose another folder for the new documents"


@dataclass(kw_only=True)
class PrivateFolderMissing(DataclassException, NotADirectoryError):
    """
    Raised when there is no private folder where one is named, which would otherwise
    read as an owner who knows nothing.
    """

    folder: Path
    """
    The folder as named.
    """

    def error_message(self) -> str:
        return f"there is no folder {self.folder.as_posix()}"

    def suggest_correction(self) -> str:
        return "correct its path, or create it; it may be empty"


@dataclass(kw_only=True)
class ShortTextOverLimit(PolicyViolation):
    """
    Raised when a text written for the owner's page has more words than it has room for.
    """

    work_name: str
    """
    The work it is about, as the file names it.
    """

    text: str
    """
    The text.
    """

    most_words: int
    """
    The most words it may have.
    """

    def error_message(self) -> str:
        word_count = len(self.text.split())
        return (
            f"the short text of {self.work_name} has {word_count} words, and there is "
            f"room for {self.most_words}: {self.text}"
        )

    def suggest_correction(self) -> str:
        return "write it shorter, or delete it and a rule makes one"


@dataclass(kw_only=True)
class QuestionsAlreadyDrawn(DataclassException, FileExistsError):
    """
    Raised when questions would be drawn over earlier ones, whose answers could then no
    longer be scored.
    """

    file: Path
    """
    The file holding the earlier questions or their key.
    """

    def error_message(self) -> str:
        return f"{self.file.as_posix()} already holds questions"

    def suggest_correction(self) -> str:
        return "answer and score those first, then move questions and key away"
