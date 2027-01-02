"""
The ways the owner's priority policy can break a rule the ranking relies on, and what is
refused of their answers about the work.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from krrood.exceptions import DataclassException

from basstler.plan.model import ManifestKey
from basstler.plan.work_classification import WorkKind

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
    Raised when a weekly target or a topic names a focus area the policy's own
    ``focus_areas`` do not declare, so no item can serve it.
    """

    focus_area_names: tuple[str, ...]
    """
    The area names a weekly target or a topic gives that the policy does not declare.
    """

    declared_area_names: tuple[str, ...]
    """
    The names of the areas the policy declares.
    """

    def error_message(self) -> str:
        return (
            "a weekly target or a topic names focus areas the policy does not "
            f"declare: {', '.join(self.focus_area_names)}"
        )

    def suggest_correction(self) -> str:
        declared = ", ".join(self.declared_area_names) or "none so far"
        return (
            f"name one of the policy's focus areas ({declared}), or declare the area "
            "under focus_areas"
        )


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


# %% answers about work


@dataclass(kw_only=True)
class MalformedWorkName(DataclassException, ValueError):
    """
    Raised when a text names no piece of work.
    """

    text: str
    """
    The text.
    """

    def error_message(self) -> str:
        return f"{self.text!r} names no piece of work"

    def suggest_correction(self) -> str:
        return (
            "write a plan item as owner/repo:plan/item and an issue as owner/repo#12, as "
            "the day's list names them"
        )


@dataclass(kw_only=True)
class AnswerLogUnreadable(DataclassException, ValueError):
    """
    Raised when a file named as a log of answers holds none this release reads.
    """

    path: Path
    """
    The file, which is left as it is.
    """

    def error_message(self) -> str:
        return (
            f"{self.path.as_posix()} holds no log of answers this release of basstler "
            "reads; the file is left as it is"
        )

    def suggest_correction(self) -> str:
        return (
            "update basstler, as a newer release may have written it; if it was cut "
            "short, put a whole copy back"
        )


@dataclass(kw_only=True)
class UnknownWork(DataclassException, LookupError):
    """
    Raised when an answer is about work the list does not know.
    """

    name: str
    """
    The name given for the work.
    """

    closest_names: tuple[str, ...]
    """
    The names most like it among the work that could have been meant.
    """

    def error_message(self) -> str:
        return f"the list knows no unfinished work named {self.name}"

    def suggest_correction(self) -> str:
        if not self.closest_names:
            return (
                "name the work as `basstler recommender next --json` does, in its field "
                "work"
            )
        return f"did you mean {' or '.join(self.closest_names)}?"


@dataclass(kw_only=True)
class NotPutOff(UnknownWork):
    """
    Raised when work is to come back that was not put off, or was taken back already.
    """

    def error_message(self) -> str:
        """
        Says that the work is not put off, unlike :meth:`UnknownWork.error_message`.
        """
        return f"{self.name} is not put off"

    def suggest_correction(self) -> str:
        """
        As :meth:`UnknownWork.suggest_correction`, unless no name is close.
        """
        if self.closest_names:
            return super().suggest_correction()
        return "nothing with a name like it is put off, so there is nothing to undo"


@dataclass(kw_only=True)
class EndNotAhead(DataclassException, ValueError):
    """
    Raised when work is to be put off until an end that cannot come.
    """

    end: str
    """
    The end given.
    """

    def error_message(self) -> str:
        return f"the work cannot be put off until {self.end}"

    def suggest_correction(self) -> str:
        return (
            f"name a day after today and before {date.max}, or other work than the one "
            "put off"
        )
