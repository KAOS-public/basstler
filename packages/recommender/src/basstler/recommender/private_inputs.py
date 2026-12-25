"""
What the owner knows about their work that no plan records, read from a private folder:
one file per kind, a missing file meaning that nothing of its kind is known.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any, Self

import pydantic
from pydantic import AfterValidator, ConfigDict, Field, TypeAdapter

from basstler.class_property import classproperty
from basstler.github.issue import Issue
from basstler.github.label import RepositoryLabel
from basstler.github.tooling_labels import GitHubLabel
from basstler.github.web_url import AbsentAsEmpty
from basstler.github.wire_form import WireForm
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.github.repository import HasRepository, IssueReference
from basstler.plan.tracking_issue import NewPlanTrackingIssue, PlanTrackingPost
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import (
    PreferenceMatchesNothing,
    WorkComparedWithItself,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import (
    HasFocusAreaName,
    NamedPolicyEntry,
    PolicySection,
)
from basstler.recommender.work_reference import (
    PlanReferenceText,
    WorkReference,
    WorkReferenceText,
)
from basstler.text_file import TextFile

# %% the files


class PrivateInputs(PolicySection, ABC):
    """
    One file of the private folder, which holds every input of one kind.

    A subclass is titled with the file's name, which the error refusing a broken file
    then gives.
    """

    @classproperty
    def file_name(cls) -> str:
        """
        The file's name within the private folder.
        """
        return cls.__pydantic_config__["title"]

    @classmethod
    def read_from(cls, *, folder: Path) -> Self:
        """
        :param folder: The private folder.
        :raises pydantic.ValidationError: If the file is broken.
        :return: What the file holds, nothing when there is no such file.
        """
        file = folder / cls.file_name
        if not file.exists():
            return cls()
        return TypeAdapter(cls).validate_json(TextFile(path=file).read())


class CalendarDayText(WireForm[date]):
    """
    A day written as ``2030-01-21``, so that no number is read as one.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> date:
        """
        :raises ValueError: If the text names no day.
        """
        return date.fromisoformat(str(value))

    def write(self, *, owned: date) -> str:
        return owned.isoformat()


class HasWorkReference(PolicySection):
    """
    An input about one piece of work.
    """

    work: Annotated[ItemReference | IssueReference, WorkReferenceText()]
    """
    The plan item or issue it is about.
    """

    @property
    def written_name(self) -> str:
        """
        The work as a file names it.
        """
        return WorkReferenceText().write(owned=self.work)

    @property
    def work_name(self) -> str:
        """
        :attr:`written_name`, the same whichever letter case it is written in.
        """
        return WorkReferenceText().caseless_name_of(reference=self.work)

    @property
    def issue_url(self) -> str | None:
        """
        The address of the page of the issue it is about in lower case, ``None`` for a
        plan item.
        """
        if not isinstance(self.work, IssueReference):
            return None
        return self.work.repository.issue_url(number=self.work.number).lower()


# %% problems


class NeedStrength(StrEnum):
    """
    How much the owner needed a problem solved when it occurred.
    """

    BLOCKED = "blocked"
    WOULD_HAVE_HELPED = "would_have_helped"
    WAS_THERE = "was_there"
    NOT_STATED = "not_stated"


class OccurrenceOrigin(StrEnum):
    """
    Whether a problem occurred in the owner's work.
    """

    REAL = "real"
    """
    It happened while the owner worked.
    """

    SIMULATED = "simulated"
    """
    It was only played through, so it is no evidence of a need.
    """


class ProblemOccurrence(PolicySection):
    """
    One time a problem was met.
    """

    day: Annotated[date, CalendarDayText()]
    """
    When it was met.
    """

    strength: NeedStrength
    """
    How much it was needed solved.
    """

    origin: OccurrenceOrigin
    """
    Whether it really happened.
    """

    evidence_url: str | None = None
    """
    Where it is recorded, ``None`` when nothing records it.
    """

    @property
    def really_blocked(self) -> bool:
        """
        Whether it stopped the owner's work.
        """
        return (
            self.strength is NeedStrength.BLOCKED
            and self.origin is OccurrenceOrigin.REAL
        )


class Problem(NamedPolicyEntry):
    """
    Something that goes wrong in the owner's work, whatever would solve it.
    """

    identifier: Annotated[str, Field(alias="id")]
    """
    The name benefit judgements give the problem.
    """

    statement: str
    """
    What goes wrong.
    """

    occurrences: tuple[ProblemOccurrence, ...] = ()
    """
    Each time it was met.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier


class Problems(PrivateInputs, config=ConfigDict(title=PrivateInputFile.PROBLEMS.name)):
    """
    The problems the owner has met.
    """

    problems: Annotated[
        tuple[Problem, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each problem once.
    """


# %% benefits


class Beneficiary(StrEnum):
    """
    A part of the owner's life that work can help.
    """

    DAILY_WORK = "daily_work"
    PHD = "phd"
    RESEARCH = "research"
    TOOLS = "tools"


class BenefitSize(StrEnum):
    """
    How much a piece of work helps a beneficiary.
    """

    LOT = "lot"
    SOME = "some"
    LITTLE = "little"
    NONE = "none"
    """
    It is known not to help, which differs from nobody having judged it.
    """


class EvidenceBasis(StrEnum):
    """
    What a benefit judgement rests on, the strongest first.
    """

    MEASURED = "measured"
    REPEATED = "repeated"
    """
    The need was met more than once.
    """

    ONCE = "once"
    """
    The need was met one time.
    """

    OPINION = "opinion"


class JudgedText(StrEnum):
    """
    Which text of the work a benefit judgement was made from.
    """

    BEFORE_START = "before_start"
    """
    Only what was written before the work began.
    """

    AFTER_START = "after_start"
    """
    Something written once it had begun, which may say how it went.
    """


class BenefitJudgement(NamedPolicyEntry, HasWorkReference):
    """
    How much one piece of work helps one beneficiary, and why it may not.
    """

    beneficiary: Beneficiary
    """
    Whom it helps.
    """

    size: BenefitSize
    """
    How much it helps.
    """

    basis: EvidenceBasis
    """
    What the judgement rests on.
    """

    reason: str
    """
    Why it helps that much, in one sentence.
    """

    counter_argument: str
    """
    The best reason it may not be worth doing.
    """

    solved_problem_ids: tuple[str, ...] = ()
    """
    The :attr:`Problem.identifier` of each problem it solves for the beneficiary.
    """

    judged_from: JudgedText | None = None
    """
    The text it was made from, ``None`` when nothing says.
    """

    @property
    def distinguishing_name(self) -> str:
        return f"{self.work_name} for {self.beneficiary.value}"

    @property
    def may_know_outcome(self) -> bool:
        """
        Whether how the work went may have entered the judgement of finished work.
        """
        if self.judged_from is None:
            return self.basis is EvidenceBasis.MEASURED
        return self.judged_from is JudgedText.AFTER_START


class BenefitJudgements(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.BENEFITS.name)
):
    """
    The benefits judged so far; one that is not listed is unknown.
    """

    judgements: Annotated[
        tuple[BenefitJudgement, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    At most one judgement of a piece of work for a beneficiary.
    """


# %% corrections


class SetAsideReason(StrEnum):
    """
    Why the owner does not want to see a piece of work.
    """

    NOT_MINE = "not_mine"
    DEFERRED = "deferred"
    DONE_ELSEWHERE = "done_elsewhere"
    SUPERSEDED = "superseded"
    HANDED_OVER = "handed_over"
    FINISHED = "finished"


class SettingAside(PolicySection):
    """
    The owner's decision to leave a piece of work out of every list.
    """

    reason: SetAsideReason
    """
    Why it is left out.
    """

    explanation: str
    """
    What makes that reason true, in one sentence.
    """


class Correction(NamedPolicyEntry, HasWorkReference):
    """
    What the plan or issue does not say, or says wrongly, about one piece of work.
    """

    focus_area_name: str | None = None
    """
    The one area whose share the work counts towards, ``None`` to leave it as planned.
    """

    set_aside: SettingAside | None = None
    """
    Why the work is never listed, ``None`` for work that may be.
    """

    deadline: Annotated[date | None, CalendarDayText()] = None
    """
    The last day the work is of use.
    """

    kind: WorkKind | None = None
    """
    What the work does to the code, ``None`` to leave it as planned.
    """

    size_bucket_name: str | None = None
    """
    The policy's size bucket the work falls in, ``None`` to leave it as planned.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name


class Corrections(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.CORRECTIONS.name)
):
    """
    The owner's corrections of what is known about their work.
    """

    corrections: Annotated[
        tuple[Correction, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    At most one correction of a piece of work.
    """


# %% preferences


class PreferenceDirection(StrEnum):
    """
    Whether the owner wants to see more or less of some work.
    """

    MORE = "more"
    LESS = "less"


class Preference(PolicySection):
    """
    What the owner wants for a while, which moves work without saying it helps.
    """

    text: str
    """
    The preference in the owner's words.
    """

    direction: PreferenceDirection
    """
    Whether matching work moves up or down.
    """

    last_day: Annotated[date, CalendarDayText()]
    """
    The last day the preference has an effect.
    """

    plans: tuple[Annotated[PlanReference, PlanReferenceText()], ...] = ()
    """
    The plans whose every item matches.
    """

    focus_area_names: tuple[str, ...] = ()
    """
    The areas whose every piece of work matches.
    """

    @pydantic.model_validator(mode="after")
    def refuse_matching_nothing(self) -> Self:
        """
        :raises PreferenceMatchesNothing: If the preference names no plan and no area.
        :return: The preference.
        """
        if self.plans or self.focus_area_names:
            return self
        raise PreferenceMatchesNothing(text=self.text)

    @cached_property
    def plan_names(self) -> frozenset[str]:
        """
        Each of :attr:`plans` as a file names it, whichever letter case it is written
        in.
        """
        return frozenset(
            PlanReferenceText().caseless_name_of(reference=plan) for plan in self.plans
        )

    def matches(
        self, *, work: ItemReference | IssueReference, focus_area_name: str | None
    ) -> bool:
        """
        :param work: A plan item or an issue.
        :param focus_area_name: The area it counts towards.
        :return: Whether the preference is about it.
        """
        if focus_area_name in self.focus_area_names:
            return True
        if not isinstance(work, ItemReference):
            return False
        return PlanReferenceText().caseless_name_holding(item=work) in self.plan_names


class Preferences(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.PREFERENCES.name)
):
    """
    The owner's preferences, past ones included.
    """

    preferences: tuple[Preference, ...] = ()
    """
    Each preference.
    """

    def in_effect_on(self, *, day: date) -> tuple[Preference, ...]:
        """
        :param day: A day.
        :return: The preferences that have not ended by then.
        """
        return tuple(
            preference for preference in self.preferences if day <= preference.last_day
        )


# %% work done


class WorkDone(HasFocusAreaName):
    """
    Work the owner finished on one day for one focus area.
    """

    day: Annotated[date, CalendarDayText()]
    """
    When it was done.
    """

    points: pydantic.NonNegativeInt
    """
    What it counts towards the week, as the policy's size buckets count points.
    """


class WorkLog(PrivateInputs, config=ConfigDict(title=PrivateInputFile.WORK_LOG.name)):
    """
    The work done so far, this week's and earlier.
    """

    work_done: tuple[WorkDone, ...] = ()
    """
    Each day's work for each area.
    """

    def last_day_until(self, *, day: date) -> date | None:
        """
        :param day: A day.
        :return: The last day by its end that work is known of, ``None`` without any.
        """
        return max(
            (work.day for work in self.work_done if work.day <= day), default=None
        )

    def days_after(self, *, day: date) -> tuple[date, ...]:
        """
        :param day: A day.
        :return: Each later day work is logged for, the earliest first.
        """
        return tuple(sorted({work.day for work in self.work_done if work.day > day}))


# %% comparisons


type WorkPair = frozenset[WorkReference]
"""
Two pieces of work, whichever way round.
"""


class HasWorkPair(PolicySection, ABC):
    """
    An input about two pieces of work.
    """

    @property
    @abstractmethod
    def pair(self) -> WorkPair:
        """
        The two pieces of work.
        """

    @property
    def pair_name(self) -> frozenset[str]:
        """
        The names of :attr:`pair`, the same whichever letter case they are written in.
        """
        return frozenset(
            WorkReferenceText().caseless_name_of(reference=work) for work in self.pair
        )


class WorkComparison(HasWorkPair):
    """
    Which of two pieces of work the owner would do first.
    """

    preferred: Annotated[ItemReference | IssueReference, WorkReferenceText()]
    """
    The one they would do first.
    """

    other: Annotated[ItemReference | IssueReference, WorkReferenceText()]
    """
    The one that can wait.
    """

    @pydantic.model_validator(mode="after")
    def refuse_one_work_twice(self) -> Self:
        """
        :raises WorkComparedWithItself: If both are the same piece of work.
        :return: The comparison.
        """
        if len(self.pair_name) == 2:
            return self
        raise WorkComparedWithItself(
            work_name=WorkReferenceText().write(owned=self.preferred)
        )

    @property
    def pair(self) -> WorkPair:
        return frozenset((self.preferred, self.other))

    @property
    def written_name(self) -> str:
        """
        The comparison in words, its work as the file names it.
        """
        preferred, other = (
            WorkReferenceText().write(owned=work)
            for work in (self.preferred, self.other)
        )
        return f"{preferred} before {other}"


class WorkComparisons(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.COMPARISONS.name)
):
    """
    The owner's comparisons, which orders are scored against.
    """

    comparisons: tuple[WorkComparison, ...] = ()
    """
    Each comparison.
    """

    @cached_property
    def last_by_pair_name(self) -> dict[frozenset[str], WorkComparison]:
        """
        The last comparison of each pair, which replaces the earlier ones, by its
        :attr:`~HasWorkPair.pair_name`.
        """
        return {comparison.pair_name: comparison for comparison in self.comparisons}


# %% issues


class DescribedIssue(Issue):
    """
    An open issue with its labels and description, as GitHub's issues API returns it.
    """

    labels: tuple[RepositoryLabel, ...] = ()
    """
    Its labels.
    """

    body: Annotated[str, AbsentAsEmpty()] = ""
    """
    Its description, in Markdown.
    """

    @property
    def is_bug(self) -> bool:
        """
        Whether the issue is labelled as a bug.
        """
        return any(label.name == GitHubLabel.BUG for label in self.labels)

    @property
    def tracks_plan(self) -> bool:
        """
        Whether the issue is where changes to a plan are announced, which is no work.
        """
        return PlanTrackingPost.opens_with_marker(
            markdown=self.body.lstrip()
        ) or self.title.startswith(NewPlanTrackingIssue.title_opening)


class DescribedIssues(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.ISSUES.name)
):
    """
    What GitHub says of the open issues beyond their title.
    """

    issues: tuple[DescribedIssue, ...] = ()
    """
    Each issue.
    """

    @cached_property
    def by_url(self) -> dict[str, DescribedIssue]:
        """
        Each issue by its page's address in lower case, which GitHub tells no address
        from another by.
        """
        return {issue.url.lower(): issue for issue in self.issues}
