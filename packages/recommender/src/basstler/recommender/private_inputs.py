"""
What the owner knows about their work that no plan records, read from a private folder:
one file per kind, a missing file meaning that nothing of its kind is known.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from string import punctuation
from typing import Annotated, Any, Self

import pydantic
from pydantic import AfterValidator, ConfigDict, Field, Json, TypeAdapter

from basstler.class_property import classproperty
from basstler.github.issue import Issue
from basstler.github.label import RepositoryLabel
from basstler.github.repository import HasRepository, IssueReference
from basstler.github.tooling_labels import GitHubLabel
from basstler.github.web_url import AbsentAsEmpty
from basstler.github.wire_form import WireForm
from basstler.plan.dependencies import ItemReference, PlanReference
from basstler.plan.tracking_issue import NewPlanTrackingIssue, PlanTrackingPost
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import (
    PreferenceMatchesNothing,
    WorkComparedWithItself,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_document import (
    HasPageAnswer,
    PageCollection,
    PageDocumentPath,
)
from basstler.recommender.priority_policy import (
    FALSE_LEFT_OUT,
    UNSET_LEFT_OUT,
    HasFocusAreaName,
    NamedPolicyEntry,
    PolicySection,
)
from basstler.recommender.text_to_owner import TextToOwner
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    PlanReferenceText,
    WorkNamedInFile,
    WorkOrPlanNamedInFile,
    WorkOrPlanReferenceText,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_task import TaskKind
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

    @classmethod
    def read_if_valid(cls, *, folder: Path) -> Self | None:
        """
        :param folder: The private folder.
        :return: What :meth:`read_from` returns, ``None`` when the file is broken.
        """
        file = folder / cls.file_name
        text = TextFile(path=file).read() if file.exists() else "{}"
        read = TypeAdapter(
            Annotated[Json[cls] | Any, Field(union_mode="left_to_right")]
        ).validate_python(text)
        return read if isinstance(read, cls) else None

    def write_to(self, *, folder: Path) -> None:
        """
        :param folder: The private folder.
        """
        text = json.dumps(self.to_json(), indent=2, ensure_ascii=False)
        TextFile(path=folder / self.file_name).write_whole(text=f"{text}\n")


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


class HasWorkOrPlanReference(PolicySection):
    """
    An input about one piece of work or about a whole plan.
    """

    work: WorkOrPlanNamedInFile
    """
    What it is about.
    """

    @property
    def written_name(self) -> str:
        """
        The work or the plan as a file names it.
        """
        return WorkOrPlanReferenceText().write(owned=self.work)

    @property
    def work_name(self) -> str:
        """
        :attr:`written_name`, the same whichever letter case it is written in.
        """
        return WorkOrPlanReferenceText().caseless_name_of(reference=self.work)

    @property
    def is_about_plan(self) -> bool:
        """
        Whether it is about a whole plan.
        """
        return isinstance(self.work, PlanReference)

    @property
    def issue_url(self) -> str | None:
        """
        The address of the page of the issue it is about in lower case, ``None`` for
        any other work.
        """
        if not isinstance(self.work, IssueReference):
            return None
        return self.work.repository.issue_url(number=self.work.number).lower()


class HasWorkReference(HasWorkOrPlanReference):
    """
    An input about one piece of work.
    """

    work: WorkNamedInFile
    """
    What it is about.
    """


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


class LostTime(StrEnum):
    """
    How much time the owner lost without what they needed.
    """

    MINUTES = "minutes"
    HOURS = "hours"
    DAY_OR_MORE = "day_or_more"


class ProblemOccurrence(HasPageAnswer):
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

    lost_time: Annotated[LostTime | None, UNSET_LEFT_OUT] = None
    """
    What it cost, ``None`` when nothing says.
    """

    doing: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What the owner was doing, in their words.
    """

    instead: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What they did instead, in their words.
    """

    words: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    What went wrong, in their words.
    """

    named_solution: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The solution they had in mind.

    .. note:: It says nothing for that solution: it only counts for the problem.
    """

    focus_area_name: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The area they were working for, ``None`` when nothing says.
    """

    ready_by: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The day they need it solved by, ``None`` when they gave none.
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


PAGE_PROBLEM_PREFIX = "need-"
"""
What the name of a problem an answer of the page makes begins with.
"""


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

    @classmethod
    def identifier_of_work(cls, *, work: WorkReference) -> str:
        """
        :param work: A piece of work the page showed.
        :return: The name of the problem that the owner's answers about needing the work
            are kept under, when no judgement says what it solves.
        """
        path = PageDocumentPath.of_work(collection=PageCollection.FEEDBACK, work=work)
        return f"{PAGE_PROBLEM_PREFIX}{path.identifier}"

    @property
    def is_from_page(self) -> bool:
        """
        Whether an answer of the page made it, rather than a reader.
        """
        return self.identifier.startswith(PAGE_PROBLEM_PREFIX)

    @property
    def real_occurrences(self) -> tuple[ProblemOccurrence, ...]:
        """
        Each time it really happened, the earliest first.
        """
        return tuple(
            sorted(
                (
                    occurrence
                    for occurrence in self.occurrences
                    if occurrence.origin is OccurrenceOrigin.REAL
                ),
                key=lambda occurrence: occurrence.day,
            )
        )

    @property
    def ready_by(self) -> date | None:
        """
        The first day the owner needs it solved by, ``None`` when they gave none.
        """
        return min(
            (
                occurrence.ready_by
                for occurrence in self.real_occurrences
                if occurrence.ready_by is not None
            ),
            default=None,
        )

    def days_met(self, *, strength: NeedStrength | None = None) -> tuple[date, ...]:
        """
        :param strength: How much it was needed solved, ``None`` for any strength.
        :return: Each day it was really met that strongly, once however often, the
            earliest first.
        """
        return tuple(
            dict.fromkeys(
                occurrence.day
                for occurrence in self.real_occurrences
                if strength is None or occurrence.strength is strength
            )
        )

    def is_met_only_in(self, *, area_name: str) -> bool:
        """
        :param area_name: A focus area.
        :return: Whether every time it was really met is known to be while working for
            that area.
        """
        occurrences = self.real_occurrences
        return bool(occurrences) and all(
            occurrence.focus_area_name == area_name for occurrence in occurrences
        )


FEWEST_SHARED_WORDS = 2
"""
How many words two problems share before they are called likely the same.
"""

FEWEST_LETTERS = 5
"""
How long a word is at least that says what a problem is about.
"""


@dataclass(frozen=True, kw_only=True)
class ProblemMatch:
    """
    Two problems that may be the same.
    """

    problem: Problem
    """
    One an answer of the page made.
    """

    other: Problem
    """
    The one it may belong to.
    """

    @property
    def shared_words(self) -> tuple[str, ...]:
        """
        The longer words both statements hold.
        """
        first, second = (
            {
                word.strip(punctuation).casefold()
                for word in problem.statement.split()
                if len(word.strip(punctuation)) >= FEWEST_LETTERS
            }
            for problem in (self.problem, self.other)
        )
        return tuple(sorted(first & second))

    @property
    def line(self) -> str:
        """
        The match as a proposal to a reader.
        """
        return (
            f"may be the same: {self.problem.identifier!r} and "
            f"{self.other.identifier!r}, which share {', '.join(self.shared_words)}; "
            "if so, move the occurrence in problems.json"
        )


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

    def needs_told_of(self, *, work: WorkReference) -> tuple[ProblemOccurrence, ...]:
        """
        :param work: A piece of work.
        :return: What the owner answered about needing it, the latest first.
        """
        identifier = Problem.identifier_of_work(work=work)
        return tuple(
            occurrence
            for problem in self.problems
            if problem.identifier == identifier
            for occurrence in reversed(problem.real_occurrences)
        )

    @property
    def likely_matches(self) -> tuple[ProblemMatch, ...]:
        """
        Each problem an answer of the page made with the earlier problem it shares the
        most words with, for a reader to decide on.
        """
        matches = []
        for position, problem in enumerate(self.problems):
            others = [
                ProblemMatch(problem=problem, other=other)
                for place, other in enumerate(self.problems)
                if place < position or not other.is_from_page
            ]
            closest = max(
                others, key=lambda match: len(match.shared_words), default=None
            )
            if (
                problem.is_from_page
                and closest is not None
                and len(closest.shared_words) >= FEWEST_SHARED_WORDS
            ):
                matches.append(closest)
        return tuple(matches)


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


class BenefitJudgement(NamedPolicyEntry, HasWorkOrPlanReference):
    """
    How much one piece of work helps one beneficiary, and why it may not; one of a whole
    plan holds for each of its items nobody judged.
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

    reason: TextToOwner
    """
    Why it helps that much, in one sentence.
    """

    counter_argument: TextToOwner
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

    def at_most_little(self, *, reason: str) -> Self:
        """
        :param reason: What the owner said against it.
        :return: The judgement with its size lowered to little at most.
        """
        if self.size in (BenefitSize.LITTLE, BenefitSize.NONE):
            return self
        return replace(
            self, size=BenefitSize.LITTLE, basis=EvidenceBasis.OPINION, reason=reason
        )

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
    At most one judgement of a piece of work or a whole plan for a beneficiary.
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

    @property
    def is_done(self) -> bool:
        """
        Whether the work was done.
        """
        return self in (self.DONE_ELSEWHERE, self.FINISHED)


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


class Correction(NamedPolicyEntry, HasWorkOrPlanReference, HasPageAnswer):
    """
    What the plan or issue does not say, or says wrongly, about one piece of work.

    .. note:: Of one about a whole plan only :attr:`focus_area_name` counts.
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

    still_open_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = None
    """
    The last day the owner said the work is not finished or still wanted, which
    overrides every sign of its end seen up to that day; ``None`` when they never did.
    """

    is_experiment_of_submitted_paper: Annotated[bool, FALSE_LEFT_OUT] = False
    """
    Whether the work is an experiment for a paper that was sent in already, whose area
    :class:`~basstler.recommender.owner_settings.PaperExperimentsSetting` decides.
    """

    plain_title: Annotated[TextToOwner | None, UNSET_LEFT_OUT] = None
    """
    What the work is in plain words, for a reader who does not know its plan; ``None``
    to keep its title.
    """

    entry_id: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The document of an entry somebody wrote on the page by hand about the work, ``None``
    without one.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    @property
    def corrects_nothing(self) -> bool:
        """
        Whether it says nothing of the work.
        """
        return replace(self, page_answer=None) == Correction(work=self.work)

    @property
    def without_answer(self) -> Correction:
        """
        The correction without what an answer of the page says of the work's end.
        """
        return replace(self, set_aside=None, still_open_on=None, page_answer=None)

    def with_answer(self, *, correction: Correction) -> Correction:
        """
        :param correction: What a later answer says of the same work's end or area.
        :return: This correction with it.
        """
        return replace(
            self,
            set_aside=correction.set_aside,
            still_open_on=correction.still_open_on or self.still_open_on,
            focus_area_name=correction.focus_area_name or self.focus_area_name,
            page_answer=correction.page_answer,
        )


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
    At most one correction of a piece of work or a whole plan.
    """


# %% preferences


class PreferenceDirection(StrEnum):
    """
    Whether the owner wants to see more or less of some work.
    """

    MORE = "more"
    LESS = "less"


class StatedPreference(HasPageAnswer):
    """
    What the owner wants for a while, in their words.
    """

    text: str
    """
    The preference in the owner's words.
    """

    direction: PreferenceDirection
    """
    Whether matching work moves up or down.
    """

    last_day: Annotated[date | None, CalendarDayText()]
    """
    The last day the preference has an effect, ``None`` until the owner changes it.
    """

    stated_on: Annotated[date | None, CalendarDayText(), UNSET_LEFT_OUT] = field(
        default=None, kw_only=True
    )
    """
    The day the owner said so, ``None`` when nothing tells.
    """

    def holds_on(self, *, day: date) -> bool:
        """
        :param day: A day.
        :return: Whether it has not ended by then.
        """
        return self.last_day is None or day <= self.last_day

    def ended_by(self, *, day: date) -> Self:
        """
        :param day: A day.
        :return: The preference with no effect after that day.
        """
        return replace(self, last_day=min(self.last_day or day, day))


class Preference(StatedPreference):
    """
    A preference for some plans or areas, which moves their work without saying it
    helps.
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

    def is_replaced_by(self, *, other: Preference) -> bool:
        """
        :param other: Another preference.
        :return: Whether the owner stated it later on the page about the same areas and
            plans.
        """
        return (
            other.page_answer is not None
            and (self.stated_on or date.min) < (other.stated_on or date.min)
            and set(self.focus_area_names) == set(other.focus_area_names)
            and self.plan_names == other.plan_names
        )

    def matches(self, *, work: WorkReference, focus_area_name: str | None) -> bool:
        """
        :param work: A piece of work.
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

    unplaced: Annotated[
        tuple[StatedPreference, ...], Field(exclude_if=lambda stated: not stated)
    ] = ()
    """
    Those that name neither plan nor area yet, so they move nothing until a reader says
    what they are about.
    """

    def in_effect_on(self, *, day: date) -> tuple[Preference, ...]:
        """
        :param day: A day.
        :return: The preferences that have not ended by then.
        """
        return tuple(
            preference
            for preference in self.preferences
            if preference.holds_on(day=day)
        )


# %% work done


@dataclass(frozen=True, kw_only=True)
class WorkStep:
    """
    One kind of step of one piece of work.
    """

    work_name: str
    """
    The work's name in lower case.
    """

    task_kind: TaskKind | None
    """
    What the owner did, ``None`` when nothing says.
    """


class LoggedWork(HasPageAnswer):
    """
    What the owner did on one day.
    """

    day: Annotated[date, CalendarDayText()]
    """
    When it was done.
    """

    task_kind: Annotated[TaskKind | None, UNSET_LEFT_OUT] = field(
        default=None, kw_only=True
    )
    """
    What the owner did, ``None`` when nothing says.
    """

    work: Annotated[WorkNamedInFile | None, UNSET_LEFT_OUT] = field(
        default=None, kw_only=True
    )
    """
    The work, ``None`` when nothing says which.
    """

    @property
    def leaves_work_open(self) -> bool:
        """
        Whether it was one step of a plan item or an issue, which goes on; work named
        only for the owner is its step.
        """
        return (
            self.task_kind is not None
            and self.task_kind.leaves_work_open
            and not isinstance(self.work, ExtraWorkReference)
        )

    @property
    def step(self) -> WorkStep | None:
        """
        The step that was done, ``None`` when nothing says of which work.
        """
        if self.work is None:
            return None
        return WorkStep(
            work_name=WorkReferenceText().caseless_name_of(reference=self.work),
            task_kind=self.task_kind,
        )


class WorkDone(HasFocusAreaName, LoggedWork):
    """
    Work the owner did on one day for one focus area.
    """

    points: Annotated[int | float, Field(ge=0)]
    """
    What it counts towards the week, as the policy's size buckets count points.
    """


class WorkDoneWithoutArea(HasWorkReference, LoggedWork):
    """
    Work the owner did that nothing gives an area, so no share takes its points.
    """


class WorkLog(PrivateInputs, config=ConfigDict(title=PrivateInputFile.WORK_LOG.name)):
    """
    The work done so far, this week's and earlier.
    """

    work_done: tuple[WorkDone, ...] = ()
    """
    Each day's work for each area.
    """

    without_area: Annotated[
        tuple[WorkDoneWithoutArea, ...], Field(exclude_if=lambda works: not works)
    ] = ()
    """
    What was done for no known area.
    """

    def days_after(self, *, day: date) -> tuple[date, ...]:
        """
        :param day: A day.
        :return: Each later day work is logged for, the earliest first.
        """
        return tuple(sorted({work.day for work in self.work_done if work.day > day}))

    @cached_property
    def days_by_work_name(self) -> dict[str, tuple[date, ...]]:
        """
        Each day a named piece of work was done, the earliest first, by its name in
        lower case.
        """
        days = defaultdict(set)
        for done in (*self.work_done, *self.without_area):
            if done.step is not None:
                days[done.step.work_name].add(done.day)
        return {name: tuple(sorted(done)) for name, done in days.items()}

    @cached_property
    def finished_day_by_work_name(self) -> dict[str, date]:
        """
        The last day each named piece of work was finished, by its name in lower case; a
        step that leaves it open finishes nothing.
        """
        return {
            done.step.work_name: done.day
            for done in sorted(
                (*self.work_done, *self.without_area), key=lambda done: done.day
            )
            if done.step is not None and not done.leaves_work_open
        }

    @cached_property
    def last_day_by_step(self) -> dict[WorkStep, date]:
        """
        The last day each step of a named piece of work was done.
        """
        return {
            done.step: done.day
            for done in sorted(
                (*self.work_done, *self.without_area), key=lambda done: done.day
            )
            if done.step is not None
        }

    @property
    def counted_once(self) -> tuple[WorkDone, ...]:
        """
        :attr:`work_done` without the later days of work said to be finished again.
        """
        return tuple(
            done
            for done in self.work_done
            if done.work is None
            or done.leaves_work_open
            or done.day
            == self.days_by_work_name[
                WorkReferenceText().caseless_name_of(reference=done.work)
            ][0]
        )

    @cached_property
    def last_day_by_work_name(self) -> dict[str, date]:
        """
        The last day each named piece of work was done, by its name in lower case.
        """
        return {name: days[-1] for name, days in self.days_by_work_name.items()}


# %% comparisons


type WorkPair = frozenset[WorkReference]
"""
Two pieces of work, whichever way round.
"""


class HasWorkPair(HasPageAnswer, ABC):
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

    preferred: WorkNamedInFile
    """
    The one they would do first.
    """

    other: WorkNamedInFile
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


class UndecidedVerdict(StrEnum):
    """
    Why a comparison of two pieces of work puts neither first.
    """

    SAME = "same"
    """
    They would help the owner about as much.
    """

    CANNOT_TELL = "cannot_tell"
    """
    The owner does not know.
    """


class UndecidedComparison(HasWorkPair):
    """
    Two pieces of work the owner put neither of first.
    """

    left: WorkNamedInFile
    """
    One of them.
    """

    right: WorkNamedInFile
    """
    The other.
    """

    verdict: UndecidedVerdict
    """
    Why neither goes first.
    """

    @property
    def pair(self) -> WorkPair:
        return frozenset((self.left, self.right))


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

    undecided: Annotated[
        tuple[UndecidedComparison, ...], Field(exclude_if=lambda pairs: not pairs)
    ] = ()
    """
    The comparisons that put neither first, which count for no order.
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
        ) or self.title.startswith(NewPlanTrackingIssue.title_start)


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
