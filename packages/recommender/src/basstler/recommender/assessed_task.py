"""
What the policy and the owner's private inputs say together about each task: the area it
counts for, whom it helps, and whether it is listed at all.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property
from pathlib import Path

from krrood.patterns.role import Role

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.plan.work_classification import WorkKind
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.area_scope import AreaScope
from basstler.recommender.counted_needs import CountedNeeds, ReviewedWorks
from basstler.recommender.exceptions import (
    CorrectionNamesNoSizeBucket,
    DatedWorkNotReady,
    PrivateFolderMissing,
    ReferencesNotReady,
    UndeclaredFocusArea,
)
from basstler.recommender.commitments import Commitment, Commitments, Verdicts
from basstler.recommender.effort_estimate import EffortEstimates, UsualEffort
from basstler.recommender.extra_work import ExtraWork, ExtraWorks, ExtraWorkTask
from basstler.recommender.goals import Goal, Goals, GoalState
from basstler.recommender.held_work import HeldWork, HeldWorks
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.noted_work import UnplannedWork, WorkNotes
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.open_pull_request_task import OpenPullRequestTask
from basstler.recommender.outside_work import (
    OutsideBenefitJudgement,
    OutsideBenefits,
    OutsideWaits,
    OutsideWorks,
    OutsideWorkTask,
)
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.page_answers import (
    NotNeededAnswer,
    PageAnswers,
    QuestionKind,
    StillWantedOption,
)
from basstler.recommender.phd_problem import FinishedParts, PhdProblem, ServedParts
from basstler.recommender.phd_work import PhdReason, PhdWork
from basstler.recommender.priority_issue import PriorityIssue, PriorityIssueTask
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgement,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    DescribedIssue,
    DescribedIssues,
    NeedStrength,
    OccurrenceOrigin,
    Preference,
    Preferences,
    Problem,
    ProblemOccurrence,
    Problems,
    SetAsideReason,
    WorkLog,
    WorkStep,
)
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.session_judgements import SessionJudgements
from basstler.recommender.shown_days import Rest, RestRule, ShownDays
from basstler.recommender.snoozed_work import (
    SnoozedWork,
    SnoozedWorks,
    WaitReadings,
)
from basstler.recommender.work_dependencies import WorkDependencies
from basstler.recommender.work_ranker import JudgedTask
from basstler.recommender.work_renames import WorkRenames
from basstler.recommender.work_reference import (
    PlanReferenceText,
    WorkReference,
    WorkReferenceText,
)
from basstler.recommender.work_state import WorkAims, WorkState
from basstler.recommender.wording import (
    CountedNoun,
)
from basstler.recommender.work_task import (
    TaskKind,
    WaitingWork,
    WorkStart,
    WorkTask,
)

# %% one task


@dataclass(frozen=True, kw_only=True)
class FreedWork:
    """
    Dated work that waits until a task is done.
    """

    title: str
    """
    What the waiting work is, its name where no task holds it.
    """

    deadline: date
    """
    The last day the waiting work is of use.
    """


@dataclass(frozen=True, kw_only=True)
class UsefulWaitingWork:
    """
    Work that cannot go on before the owner did a task, and whom it helps.
    """

    title: str
    """
    What it is.
    """

    benefits: tuple[BenefitJudgement, ...]
    """
    Whom it helps, at least one benefit.
    """


@dataclass(eq=False, kw_only=True)
class AssessedTask(Role[JudgedTask]):
    """
    A judged task with everything the owner's private inputs say about it.
    """

    size_buckets: tuple[SizeBucket, ...]
    """
    The policy's size buckets, smallest first.
    """

    known_size_bucket: SizeBucket | None
    """
    The bucket the owner's correction or else the plan puts the task in, ``None`` when
    neither says.

    .. note:: The judged task keeps the plan's own.
    """

    assumed_size_bucket: SizeBucket
    """
    The bucket whose points the task counts when nothing sizes it.
    """

    middle_size_bucket: SizeBucket
    """
    The middle bucket of the sized tasks.
    """

    usual_effort: UsualEffort | None
    """
    What finished work usually took, ``None`` while too little is finished.
    """

    correction: Correction
    """
    The owner's correction of the task, one correcting nothing when there is none.
    """

    benefits: tuple[BenefitJudgement, ...]
    """
    The benefits judged so far; a beneficiary without one is unknown.
    """

    benefits_only_shown: tuple[OutsideBenefitJudgement, ...] = ()
    """
    Benefits judged too unsurely to order the task by them.
    """

    solved_problems: tuple[Problem, ...]
    """
    The known problems the task solves.
    """

    preferences_in_effect: tuple[Preference, ...]
    """
    The preferences that have not ended, whether or not they match the task.
    """

    issue: DescribedIssue | None
    """
    The task's issue, ``None`` for a plan item or an issue nothing describes.
    """

    freed_work: FreedWork | None = None
    """
    The most urgent of the dated work waiting for the task, ``None`` without any.
    """

    absence_reason: AbsenceReason | None = None
    """
    What keeps the task off the list for now, ``None`` when nothing does.
    """

    goals: tuple[Goal, ...] = ()
    """
    The active goals it belongs to, or whose work waits for it.
    """

    commitment: Commitment | None = None
    """
    The result the owner wants of it by a day, ``None`` without any.
    """

    state: WorkState = WorkState.IDEA
    """
    How far it is from an end.
    """

    observed_end: ObservedEnd | None = None
    """
    The sign that it is over, ``None`` without one the owner did not contradict.
    """

    confirmed_day: date | None = None
    """
    A day its plan names that the owner said is real, ``None`` without one.
    """

    phd_reasons: tuple[PhdReason, ...] = ()
    """
    Why the task counts for the PhD, none when it does not.
    """

    titles_waiting: tuple[str, ...] = ()
    """
    What the owner put off until the task is over.
    """

    work_freed: tuple[UsefulWaitingWork, ...] = ()
    """
    What can go on once the owner did the task, what they put off for it leading; none
    where a session does it.
    """

    needs_told: tuple[ProblemOccurrence, ...] = ()
    """
    What the owner answered on the page about needing the task itself, the latest first.

    .. note:: It explains the task, and counts nothing for it.
    """

    goal_work_waiting: str | None = None
    """
    What the work of a goal is that cannot start before the task, ``None`` when the task
    belongs to the goal itself or to none.
    """

    observed: ObservedWork | None = None
    """
    What was seen of its work, ``None`` when nothing was.
    """

    open_pull_request: SeenPullRequest | None = None
    """
    The open pull request with its work as last read, ``None`` when none was seen.
    """

    priority_issue: PriorityIssue | None = None
    """
    Its issue where that goes before all other work, ``None`` for any other task.
    """

    counted_area_names: tuple[str, ...]
    """
    The areas the task's points are split between, the one it is listed for first; none
    when nothing says.
    """

    @property
    def work_name(self) -> str:
        """
        The name every private input knows its work by, in one letter case.
        """
        return WorkReferenceText().caseless_name_of(reference=self.work_reference)

    @property
    def task_kind(self) -> TaskKind:
        """
        What the owner does: with an open pull request what that needs, else what the
        task says.
        """
        if self.open_pull_request is None:
            return self.associated_object.task_kind
        return self.open_pull_request.needed_task_kind

    @property
    def is_about_existing_work(self) -> bool:
        """
        Whether the owner decides or reviews something that exists already.
        """
        return self.task_kind.is_about_existing_work

    @property
    def names_waited_for(self) -> tuple[str, ...]:
        """
        The name of each piece of work its plan says it builds on.
        """
        if self.observed is None:
            return ()
        return tuple(
            WorkReferenceText().caseless_name_of(reference=needed)
            for needed in self.observed.waits_for
        )

    @property
    def unsent_comment_count(self) -> int:
        """
        How many comments of a review the owner began and never sent.
        """
        if self.open_pull_request is None:
            return 0
        return self.open_pull_request.unsent_comment_count

    @property
    def start(self) -> WorkStart:
        """
        How the owner begins: a review on the page of its pull request, with the command
        of a session what a session does with that, any other task as it says itself.
        """
        if self.open_pull_request is None:
            return self.associated_object.start
        resolution = self.open_pull_request.resolution_of(work=self.work_reference)
        return WorkStart(
            url=self.open_pull_request.reference.url,
            command=(
                resolution.command_line if self.task_kind is TaskKind.BUILD else None
            ),
            text=self.open_pull_request.first_step,
        )

    @property
    def actionable_because(self) -> str:
        """
        Why the task can be done now: with an open pull request what that needs, else
        what the task says.
        """
        if self.open_pull_request is None:
            return self.associated_object.actionable_because
        return self.open_pull_request.actionable_because

    @property
    def plain_title(self) -> str:
        """
        What the task is, in the owner's plain words where they gave any.
        """
        return self.correction.plain_title or self.title

    @property
    def own_deadline(self) -> date | None:
        """
        The last day the task itself is of use, as corrected, or the day the owner wants
        its result or a problem it solves done by, or said is a real one, when that is
        first.
        """
        days = (
            self.correction.deadline or self.associated_object.deadline,
            None if self.commitment is None else self.commitment.day,
            self.confirmed_day,
            *(problem.ready_by for problem in self.solved_problems),
        )
        return min((day for day in days if day is not None), default=None)

    @property
    def frees_dated_work_first(self) -> bool:
        """
        Whether work waiting for the task is due before the task itself.
        """
        if self.freed_work is None:
            return False
        own_deadline = self.own_deadline
        return own_deadline is None or self.freed_work.deadline < own_deadline

    @property
    def deadline(self) -> date | None:
        """
        The day the task or the work waiting for it is due, whichever is first.
        """
        if self.frees_dated_work_first:
            return self.freed_work.deadline
        return self.own_deadline

    @property
    def focus_area_name(self) -> str | None:
        """
        The area the task is listed for, ``None`` when nothing says.
        """
        return next(iter(self.counted_area_names), None)

    @property
    def is_area_judged(self) -> bool:
        """
        Whether the private inputs give the area, rather than only the plan's label.
        """
        return (
            isinstance(self.root_persistent_entity, ExtraWorkTask)
            or bool(self.phd_reasons)
            or self.correction.focus_area_name is not None
            or not (self.focus_area_names or self.priority_issue)
        )

    @property
    def is_judged_by_plan(self) -> bool:
        """
        Whether whom it helps is known only of its whole plan.
        """
        return any(benefit.is_about_plan for benefit in self.benefits)

    @property
    def is_new_idea(self) -> bool:
        """
        Whether it is work nobody began, aims at or waits for an answer about.
        """
        return self.state is WorkState.IDEA and self.priority_issue is None

    @property
    def points_for_each_area(self) -> float:
        """
        What the task counts towards each of :attr:`counted_area_names`.
        """
        if len(self.counted_area_names) < 2:
            return self.ledger_points
        return self.ledger_points / len(self.counted_area_names)

    @property
    def points_by_area(self) -> dict[str, float]:
        """
        :attr:`points_for_each_area` by the area's name.
        """
        return dict.fromkeys(self.counted_area_names, self.points_for_each_area)

    @property
    def is_effort_known(self) -> bool:
        """
        Whether anything says what the task takes: it is sized, or takes no effort.
        """
        return self.takes_no_effort or self.known_size_bucket is not None

    @property
    def ledger_points(self) -> int:
        """
        What the task counts towards a day or a week: its bucket's points, none when it
        takes no effort.
        """
        if self.takes_no_effort:
            return 0
        return (self.known_size_bucket or self.assumed_size_bucket).points

    @property
    def effort(self) -> float:
        """
        What the task takes when it is compared with others, from 0 for none to 1 for
        the largest size bucket; the middle of the sized ones while nobody knows.
        """
        points = (
            self.ledger_points
            if self.is_effort_known
            else self.middle_size_bucket.points
        )
        return points / self.size_buckets[-1].points

    @property
    def unknown_size_text(self) -> str | None:
        """
        What is said of the size nobody wrote down, ``None`` when it is known.
        """
        if self.is_effort_known:
            return None
        if self.usual_effort is not None:
            return f"size not known, {self.usual_effort.text}"
        points = CountedNoun(count=self.ledger_points, singular="point").text
        return f"size not known, counted as {points}"

    @property
    def matching_preferences(self) -> tuple[Preference, ...]:
        """
        The preferences in effect about the task's plan or area.
        """
        return tuple(
            preference
            for preference in self.preferences_in_effect
            if preference.matches(
                work=self.work_reference, focus_area_name=self.focus_area_name
            )
        )

    @property
    def known_kind(self) -> WorkKind | None:
        """
        What the task's work does to the code, ``None`` when nothing says: an issue is a
        bug only when labelled as one.
        """
        if self.correction.kind is not None:
            return self.correction.kind
        if not isinstance(self.work_reference, IssueReference):
            return self.kind
        labelled_bug = self.issue is not None and self.issue.is_bug
        return WorkKind.BUG if labelled_bug else None

    @property
    def tracks_plan(self) -> bool:
        """
        Whether the task's issue is only where changes to a plan are announced.
        """
        if self.issue is not None:
            return self.issue.tracks_plan
        return isinstance(
            self.work_reference, IssueReference
        ) and self.title.startswith(NewPlanTrackingIssue.title_start)

    @property
    def set_aside_reason(self) -> SetAsideReason | None:
        """
        Why the owner's correction, else a certain sign that it is over, leaves the task
        out; ``None`` when neither does.
        """
        if self.correction.set_aside is not None:
            return self.correction.set_aside.reason
        end = self.observed_end
        if end is None or end.certainty is ObservationCertainty.LIKELY:
            return None
        return end.state

    @property
    def is_never_listed(self) -> bool:
        """
        Whether the task is no work or its owner set it aside.
        """
        return self.tracks_plan or self.set_aside_reason is not None

    @property
    def left_out_reason(self) -> SetAsideReason | AbsenceReason | None:
        """
        Why the task cannot be listed today although it is work, ``None`` when it can.
        """
        return self.set_aside_reason or self.absence_reason

    @property
    def is_listable(self) -> bool:
        """
        Whether today's list may hold the task.
        """
        return not self.is_never_listed and self.absence_reason is None

    @property
    def is_benefit_known(self) -> bool:
        """
        Whether the benefit for at least one beneficiary was judged.
        """
        return bool(self.benefits)

    @property
    def is_known_useful(self) -> bool:
        """
        Whether the task is known to help someone.
        """
        return any(benefit.size is not BenefitSize.NONE for benefit in self.benefits)

    @property
    def is_worth_listing(self) -> bool:
        """
        Whether the list may hold the task without asking first whom it helps: its issue
        goes first, it or the work it frees helps someone, the owner waits for it, or it
        is a review whose comments help nobody until they are sent.
        """
        if self.priority_issue is not None or self.work_freed:
            return True
        is_wanted_now = self.unsent_comment_count > 0 or bool(self.titles_waiting)
        return self.is_known_useful or (is_wanted_now and not self.helps_nobody)

    @property
    def helps_nobody(self) -> bool:
        """
        Whether every beneficiary is known to get nothing from the task, apart from
        those whose judgement is :attr:`benefits_only_shown`.
        """
        only_shown = {benefit.beneficiary for benefit in self.benefits_only_shown}
        return all(
            size is BenefitSize.NONE
            for beneficiary, size in self.sizes_by_beneficiary.items()
            if beneficiary not in only_shown
        )

    @property
    def is_usefulness_open(self) -> bool:
        """
        Whether nobody knows whom a task helps that is not listed without knowing it.
        """
        return not self.is_worth_listing and not self.helps_nobody

    @property
    def sizes_by_beneficiary(self) -> dict[Beneficiary, BenefitSize | None]:
        """
        How much the task helps each beneficiary, ``None`` where it is unknown.
        """
        known = {benefit.beneficiary: benefit.size for benefit in self.benefits}
        return {beneficiary: known.get(beneficiary) for beneficiary in Beneficiary}

    @property
    def blocked_days(self) -> dict[date, ProblemOccurrence]:
        """
        Each day a problem the task solves really blocked the owner, latest first, with
        one of its occurrences.
        """
        blocking = {
            occurrence.day: occurrence
            for problem in self.solved_problems
            for occurrence in problem.occurrences
            if occurrence.really_blocked
        }
        return dict(sorted(blocking.items(), reverse=True))

    def evidence_url_of(self, *, benefit: BenefitJudgement) -> str | None:
        """
        :param benefit: One of :attr:`benefits`.
        :return: Where the problems it solves were last recorded as really met, ``None``
            when nothing records them.
        """
        recorded = [
            occurrence
            for problem in self.solved_problems
            if problem.identifier in benefit.solved_problem_ids
            for occurrence in problem.occurrences
            if occurrence.origin is OccurrenceOrigin.REAL
            and occurrence.evidence_url is not None
        ]
        if not recorded:
            return None
        return max(recorded, key=lambda occurrence: occurrence.day).evidence_url


# %% the private folder

HIDDEN_FILE_PREFIX = "."
"""
What the name of a file that tools keep for themselves begins with.
"""


@dataclass(frozen=True, kw_only=True)
class OwnerKnowledge:
    """
    Every private input about the owner's work, none known by default.
    """

    problems: Problems = Problems()
    """
    The problems the owner met.
    """

    benefits: BenefitJudgements = BenefitJudgements()
    """
    How much work helps whom.
    """

    session_judgements: SessionJudgements = SessionJudgements()
    """
    What a session judged of the work nobody else judged.
    """

    corrections: Corrections = Corrections()
    """
    What plans and issues leave out or say wrongly.
    """

    preferences: Preferences = Preferences()
    """
    What the owner wants more or less of.
    """

    work_log: WorkLog = WorkLog()
    """
    The work done so far.
    """

    issues: DescribedIssues = DescribedIssues()
    """
    The open issues' labels and descriptions.
    """

    extra_work: ExtraWorks = ExtraWorks()
    """
    The work no plan holds.
    """

    reviewed_works: ReviewedWorks = ReviewedWorks()
    """
    The open work that came from their reviews.
    """

    counted_needs: CountedNeeds = CountedNeeds()
    """
    The problems counted in their reviews and chats.
    """

    outside_works: OutsideWorks = OutsideWorks()
    """
    The work of repositories no ranking covers.
    """

    outside_benefits: OutsideBenefits = OutsideBenefits()
    """
    How much that work helps whom.
    """

    outside_waits: OutsideWaits = OutsideWaits()
    """
    What some of that work needs of the owner.
    """

    snoozed: SnoozedWorks = SnoozedWorks()
    """
    The work put off.
    """

    page_answers: PageAnswers = PageAnswers()
    """
    What the owner answered on the page.
    """

    settings: OwnerSettings = OwnerSettings()
    """
    What they chose of the recommender's own rules.
    """

    phd_problem: PhdProblem = PhdProblem()
    """
    The problem their PhD solves.
    """

    served_parts: ServedParts = ServedParts()
    """
    The work that serves it.
    """

    finished_parts: FinishedParts = FinishedParts()
    """
    What finished work did for it.
    """

    work_notes: WorkNotes = WorkNotes()
    """
    The work they noted by hand.
    """

    most_days_put_off: int = 2
    """
    On how many days work may be put off before the owner is asked whether they still
    want it.
    """

    days_a_step_rests: int = 7
    """
    How many days after a step was done the same step of that work stays off the list.
    """

    days_to_say_finished: int = 3
    """
    How many days work that may be finished stays off the list for the owner's answer.
    """

    observations: Observations = Observations()
    """
    What the last look saw of the work.
    """

    goals: Goals = Goals()
    """
    What the owner wants done by a day.
    """

    held: HeldWorks = HeldWorks()
    """
    What waits for an answer they are asked for on another page.
    """

    commitments: Commitments = Commitments()
    """
    The single pieces of work they want a result of.
    """

    verdicts: Verdicts = Verdicts()
    """
    The work they closed with what they learned.
    """

    shown: ShownDays = ShownDays()
    """
    What the page showed on each day.
    """

    effort: EffortEstimates = EffortEstimates()
    """
    What finished work took.
    """

    unknown_file_names: tuple[str, ...] = ()
    """
    The files of the folder that hold no kind of input, such as one misspelt.
    """

    @classmethod
    def read_from(cls, *, folder: Path) -> OwnerKnowledge:
        """
        :param folder: The private folder.
        :raises PrivateFolderMissing: If there is no such folder.
        :raises pydantic.ValidationError: If one of its files is broken.
        :return: What the folder's files hold, renamed items under their names of today.
        """
        if not folder.is_dir():
            raise PrivateFolderMissing(folder=folder)
        page_answers = PageAnswers.read_from(folder=folder)
        observations = Observations.read_from(folder=folder)
        held = HeldWorks.read_from(folder=folder)
        stated = cls(
            problems=Problems.read_from(folder=folder),
            benefits=BenefitJudgements.read_from(folder=folder),
            session_judgements=SessionJudgements.read_from(folder=folder),
            corrections=Corrections.read_from(folder=folder),
            preferences=Preferences.read_from(folder=folder),
            work_log=WorkLog.read_from(folder=folder),
            issues=DescribedIssues.read_from(folder=folder),
            extra_work=ExtraWorks.read_from(folder=folder),
            reviewed_works=ReviewedWorks.read_from(folder=folder),
            counted_needs=CountedNeeds.read_from(folder=folder),
            outside_works=OutsideWorks.read_from(folder=folder),
            outside_benefits=OutsideBenefits.read_from(folder=folder),
            outside_waits=OutsideWaits.read_from(folder=folder),
            snoozed=SnoozedWorks.read_from(folder=folder).understood_by(
                readings=WaitReadings.read_from(folder=folder)
            ),
            page_answers=page_answers,
            settings=OwnerSettings.read_from(folder=folder),
            goals=Goals.read_from(folder=folder)
            .decided_by(answers=page_answers)
            .held_by(held=held),
            held=held,
            commitments=Commitments.read_from(folder=folder),
            verdicts=Verdicts.read_from(folder=folder),
            phd_problem=PhdProblem.read_from(folder=folder),
            served_parts=ServedParts.read_from(folder=folder),
            finished_parts=FinishedParts.read_from(folder=folder),
            work_notes=WorkNotes.read_from(folder=folder),
            shown=ShownDays.read_from(folder=folder),
            effort=EffortEstimates.read_from(folder=folder),
            unknown_file_names=tuple(
                sorted(
                    file.name
                    for file in folder.iterdir()
                    if file.is_file()
                    and not file.name.startswith(HIDDEN_FILE_PREFIX)
                    and Path(file.name) not in PrivateInputFile
                )
            ),
        )
        renames = WorkRenames.seen_in(observations=observations)
        known = renames.applied_to(value=stated)
        return replace(
            known,
            observations=observations,
            commitments=known.commitments.not_ended_by(verdicts=known.verdicts),
            verdicts=known.verdicts.not_reopened_by(commitments=known.commitments),
        )

    @cached_property
    def aims(self) -> WorkAims:
        """
        What the owner aims at, and what was seen of the rest.
        """
        return WorkAims(
            goals=self.goals,
            commitments=self.commitments,
            observations=self.observations,
            corrections=self.corrections,
            page_answers=self.page_answers,
        )

    def refuse_names_undeclared_in(self, *, policy: PriorityPolicy) -> None:
        """
        :param policy: The policy declaring the focus areas and size buckets.
        :raises UndeclaredFocusArea: If an input names an area the policy lacks.
        :raises CorrectionNamesNoSizeBucket: If a correction names a bucket it lacks.
        """
        area_names = (
            *(
                correction.focus_area_name
                for correction in self.corrections.corrections
            ),
            *(
                area_name
                for preference in self.preferences.preferences
                for area_name in preference.focus_area_names
            ),
            *(work.focus_area_name for work in self.work_log.work_done),
            *(extra.focus_area_name for extra in self.extra_work.works),
            *(work.focus_area_name for work in self.outside_works.items),
            *(goal.focus_area_name for goal in self.goals.goals),
            *(
                judgement.focus_area_name
                for judgement in self.session_judgements.judgements
            ),
        )
        undeclared = tuple(
            dict.fromkeys(
                name
                for name in area_names
                if name is not None and name not in policy.focus_area_names
            )
        )
        if undeclared:
            raise UndeclaredFocusArea(
                focus_area_names=undeclared, declared_area_names=policy.focus_area_names
            )
        for correction in self.corrections.corrections:
            bucket_name = correction.size_bucket_name
            if bucket_name is not None and (
                policy.size_bucket_named(bucket_name=bucket_name) is None
            ):
                raise CorrectionNamesNoSizeBucket(
                    work_name=correction.work_name,
                    size_bucket_name=bucket_name,
                    declared_bucket_names=policy.size_bucket_names,
                )

    def last_sign_of(self, *, work_name: str) -> date | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The last day the owner answered about it or somebody worked on it,
            ``None`` when nothing says.
        """
        observed = self.observations.work_by_name.get(work_name)
        commitment = self.commitments.by_work_name.get(work_name)
        put_off = self.snoozed.last_about(work_name=work_name)
        signs = (
            None if observed is None else observed.last_real_change,
            None if commitment is None else commitment.given_at.date(),
            None if put_off is None else put_off.put_off_on,
            self.work_log.last_day_by_work_name.get(work_name),
            self.page_answers.last_day_answered_about(work_name=work_name),
        )
        return max(filter(None, signs), default=None)

    def last_rest_of(self, *, work_name: str, day: date) -> Rest | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :param day: The day of a list.
        :return: Its last rest begun before that day, over or not, ``None`` without one.
        """
        return RestRule().last_rest(
            shown_on=self.shown.days_of_work(work_name=work_name, before=day),
            last_sign=self.last_sign_of(work_name=work_name),
        )

    @cached_property
    def correction_by_work_name(self) -> dict[str, Correction]:
        """
        Each correction by its :attr:`~HasWorkOrPlanReference.work_name`.
        """
        return {
            correction.work_name: correction
            for correction in self.corrections.corrections
        }

    @cached_property
    def work_by_entry_id(self) -> dict[str, WorkReference]:
        """
        The work of each page entry somebody wrote by hand: the extra work of its name,
        unless a correction names another.
        """
        return {
            **{extra.identifier: extra.reference for extra in self.extra_work.works},
            **{
                correction.entry_id: correction.work
                for correction in self.corrections.corrections
                if correction.entry_id is not None
            },
        }

    @cached_property
    def entry_id_by_work_name(self) -> dict[str, str]:
        """
        The page entry somebody wrote by hand about a piece of work, whose place its
        entry takes so that the answers given there stay with it.
        """
        return {
            correction.work_name: correction.entry_id
            for correction in self.corrections.corrections
            if correction.entry_id is not None
        }

    def preferences_on(self, *, day: date) -> tuple[Preference, ...]:
        """
        :param day: A day.
        :return: The preferences that hold then, without those the owner ended when they
            were asked.
        """
        return tuple(
            preference
            for preference in self.preferences.in_effect_on(day=day)
            if preference.page_answer is None
            or (
                answer := self.page_answers.last_answer_about_preference(
                    identifier=preference.page_answer.identifier
                )
            )
            is None
            or answer.option != StillWantedOption.DROP
        )

    @cached_property
    def benefits_by_work_name(self) -> dict[str, tuple[BenefitJudgement, ...]]:
        """
        The judgements of each piece of work by its :attr:`~HasWorkReference.work_name`,
        at most a little of what the owner said their work goes on without.
        """
        lowered = {
            work_name: answer.lowered(
                judgements=self._judged_by_work_name.get(work_name, ())
            )
            for work_name, answer in self.not_needed_by_work_name.items()
        }
        return {**self._judged_by_work_name, **lowered}

    def benefits_of(self, *, work: WorkReference) -> tuple[BenefitJudgement, ...]:
        """
        :param work: A piece of work.
        :return: Its own judgements, those of its plan for a plan item without any.
        """
        work_name = WorkReferenceText().caseless_name_of(reference=work)
        own = self.benefits_by_work_name.get(work_name, ())
        if (
            own
            or not isinstance(work, ItemReference)
            or self.outside_benefits.only_shown_of(work_name=work_name)
        ):
            return own
        plan_name = PlanReferenceText().caseless_name_holding(item=work)
        judgements = self._judged_by_work_name.get(plan_name, ())
        answer = self.not_needed_by_work_name.get(work_name)
        return judgements if answer is None else answer.lowered(judgements=judgements)

    def planned_area_of(
        self, *, work: WorkReference | None, label: str | None
    ) -> str | None:
        """
        :param work: A piece of work, ``None`` when nothing names it.
        :param label: The area its plan's manifest or its issue gives, ``None`` without
            one.
        :return: That area, else the one the owner gave the whole plan, else the one a
            session gave the work or its plan, ``None`` when nothing says.
        """
        if label is not None or work is None:
            return label
        work_name = WorkReferenceText().caseless_name_of(reference=work)
        session_area = self.session_judgements.area_of(work_name=work_name)
        if not isinstance(work, ItemReference):
            return session_area
        plan_name = PlanReferenceText().caseless_name_holding(item=work)
        correction = self.correction_by_work_name.get(plan_name)
        return (
            (correction and correction.focus_area_name)
            or session_area
            or self.session_judgements.area_of(work_name=plan_name)
        )

    def is_judged(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work or a whole plan, its name in lower case.
        :return: Whether anybody judged whom it helps, apart from its plan.
        """
        return work_name in self._judged_by_work_name or bool(
            self.outside_benefits.only_shown_of(work_name=work_name)
        )

    @cached_property
    def _judged_by_work_name(self) -> dict[str, tuple[BenefitJudgement, ...]]:
        """
        The judgements of each piece of work and each whole plan by its
        :attr:`~HasWorkOrPlanReference.work_name`; one of :attr:`benefits` replaces what
        the extra work says of itself, and a session's counts where there is no other.
        """
        judgements = (
            *(
                judgement
                for extra in self.extra_work.works
                for judgement in extra.judgements
            ),
            *self.outside_benefits.ranking,
            *self.benefits.judgements,
        )
        last_judgements = {
            judgement.distinguishing_name: judgement for judgement in judgements
        }
        benefits: defaultdict[str, tuple[BenefitJudgement, ...]] = defaultdict(tuple)
        for benefit in last_judgements.values():
            benefits[benefit.work_name] += (benefit,)
        judged_by_session = {
            work_name: judgement.benefits
            for work_name, judgement in self.session_judgements.by_work_name.items()
        }
        return {**judged_by_session, **benefits}

    @cached_property
    def priority_issue_by_work_name(self) -> dict[str, PriorityIssue]:
        """
        Each open issue of an account the owner still wants first, by its name.
        """
        return {
            issue.work_name: issue
            for issue in self.observations.priority_issues
            if any(
                issue.author.is_same_account(other=account)
                for account in self.settings.priority_issue_authors
            )
        }

    def own_tasks(
        self, *, ranked: Iterable[WorkTask], waiting: Iterable[WaitingWork]
    ) -> tuple[WorkTask, ...]:
        """
        :param ranked: The tasks of a ranking.
        :param waiting: The work it says waits on someone else.
        :return: Those tasks, the extra work, the work outside the ranking, each open
            pull request seen that neither names, one said to wait only where a review
            was begun, and each issue that goes first.
        """
        ranked = tuple(ranked)
        ranked_names = {
            WorkReferenceText().caseless_name_of(reference=task.work_reference)
            for task in ranked
        }
        known_urls = {
            *(work.page_url.lower() for work in waiting),
            *self.outside_works.pull_request_urls,
        }
        seen_tasks = (
            *(
                OpenPullRequestTask(pull_request=work.pull_request, landed_work=work)
                for work in self.observations.works
                if work.has_open_pull_request
            ),
            *(
                OpenPullRequestTask(pull_request=pull_request)
                for pull_request in self.observations.waiting_pull_requests
            ),
        )
        pull_request_tasks = {
            WorkReferenceText().caseless_name_of(reference=task.work_reference): task
            for task in seen_tasks
            if task.pull_request.unsent_comment_count > 0
            or known_urls.isdisjoint(task.page_urls)
        }
        outside_tasks = {task.work.work_name: task for task in self._outside_tasks()}
        own_tasks = {
            **{
                work_name: PriorityIssueTask(issue=issue)
                for work_name, issue in self.priority_issue_by_work_name.items()
            },
            **pull_request_tasks,
            **outside_tasks,
            **{
                work_name: task
                for work_name, task in pull_request_tasks.items()
                if task.pull_request.unsent_comment_count > 0
            },
        }
        return (
            *ranked,
            *self.extra_work.tasks,
            *(
                task
                for work_name, task in own_tasks.items()
                if work_name not in ranked_names
            ),
        )

    def _outside_tasks(self) -> Iterator[OutsideWorkTask]:
        """
        :return: Taking up each piece of work outside the ranking that is the owner's
            turn.
        """
        needed_answers = {
            wait.work_name: wait.needed_answer for wait in self.outside_waits.waits
        }
        for work in self.outside_works.items:
            if work.is_owners_turn:
                yield OutsideWorkTask(
                    work=work,
                    needed_answer=needed_answers.get(work.work_name),
                    has_visible_end=self.observations.shows_end_of(
                        work=work.work, task_kind=work.task_kind
                    ),
                )

    def absence_reason_of(self, *, task: WorkTask, day: date) -> AbsenceReason | None:
        """
        :param task: Something the owner could do.
        :param day: The day of the list.
        :return: What keeps it off that list, ``None`` when nothing does.
        """
        work_name = WorkReferenceText().caseless_name_of(reference=task.work_reference)
        if isinstance(task, ExtraWorkTask) and task.extra.has_lapsed_on(day=day):
            return AbsenceReason.LAPSED
        if obstacle := self._obstacle_to(work_name=work_name, day=day):
            return obstacle
        if isinstance(task, ExtraWorkTask) and (
            early := self._early_reason_of(extra=task.extra, day=day)
        ):
            return early
        return self._rest_reason_of(work_name=work_name, day=day)

    def _obstacle_to(self, *, work_name: str, day: date) -> AbsenceReason | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :param day: The day of the list.
        :return: Why nobody can go on with it, ``None`` when somebody can.
        """
        if work_name in self.verdicts.by_work_name:
            return AbsenceReason.CLOSED_WITH_VERDICT
        if work_name in self.done_day_by_work_name:
            return AbsenceReason.DONE
        if any(work_name in held.work_names for held in self.held.held):
            return AbsenceReason.HELD
        if work_name in self._names_waiting_for_owner(day=day):
            return AbsenceReason.WAITS_FOR_OWNER
        if self._is_blocked(work_name=work_name):
            return AbsenceReason.BLOCKED
        return None

    def _rest_reason_of(self, *, work_name: str, day: date) -> AbsenceReason | None:
        """
        :param work_name: A piece of work somebody can go on with, its name in lower
            case.
        :param day: The day of the list.
        :return: Why the owner does not want it on the list, ``None`` when they may.
        """
        if work_name in self.not_needed_by_work_name:
            return AbsenceReason.NOT_NEEDED
        snoozed = self.snoozed.last_about(work_name=work_name)
        if snoozed is not None and snoozed.holds_on(day=day):
            if snoozed.is_waiting and not self.is_awaited_over(put_off=snoozed):
                return AbsenceReason.WAITS_FOR_OTHER_WORK
            if snoozed.until is None and not snoozed.is_waiting:
                return AbsenceReason.PUT_OFF_FOR_GOOD
            if snoozed.until is not None:
                return AbsenceReason.PUT_OFF
        days_put_off = self.snoozed.count_days_put_off(
            work_name=work_name,
            after=self.page_answers.last_day_wanted(work_name=work_name),
        )
        if days_put_off > self.most_days_put_off:
            return AbsenceReason.ASKED_ABOUT
        if held_reason := self.aims.held_reason_of(work_name=work_name):
            return held_reason
        if self._is_asked_if_finished(work_name=work_name, day=day):
            return AbsenceReason.MAY_BE_FINISHED
        return None

    def _is_blocked(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work.
        :return: Whether its plan was seen to say that something blocks it.
        """
        observed = self.observations.work_by_name.get(work_name)
        return observed is not None and observed.is_blocked

    def _is_asked_if_finished(self, *, work_name: str, day: date) -> bool:
        """
        :param work_name: A piece of work.
        :param day: The day of the list.
        :return: Whether it may be over and the owner has still time to say so.
        """
        end = self.aims.end_of(work_name=work_name)
        if end is None or end.certainty is not ObservationCertainty.LIKELY:
            return False
        first_asked = self.first_day_asked_if_finished(work_name=work_name)
        return (
            first_asked is None or (day - first_asked).days < self.days_to_say_finished
        )

    def first_day_asked_if_finished(self, *, work_name: str) -> date | None:
        """
        :param work_name: A piece of work.
        :return: The first day the page asked whether it is over since the owner last
            said that it is not, ``None`` when it never did.
        """
        return self.shown.first_day_asked(
            kind=QuestionKind.FINISHED,
            work_name=work_name,
            after=self.aims.still_open_on_by_work_name.get(work_name),
        )

    def _early_reason_of(self, *, extra: ExtraWork, day: date) -> AbsenceReason | None:
        """
        :param extra: Work no plan holds.
        :param day: The day of the list.
        :return: Why nothing needs it now although it is free to start, ``None`` when
            something does or it is neither read nor written.
        """
        if extra.task_kind is TaskKind.READ:
            return self._early_reason_of_reading(extra=extra)
        if extra.task_kind is not TaskKind.WRITE:
            return None
        work_name = WorkReferenceText().caseless_name_of(reference=extra.reference)
        is_for_document = (
            self.aims.commitment_of(work_name=work_name, day=day) is not None
            or len(self.goals_stepped_to(work_name=work_name, day=day)) > 0
        )
        return None if is_for_document else AbsenceReason.KEPT_AS_MATERIAL

    def _early_reason_of_reading(self, *, extra: ExtraWork) -> AbsenceReason | None:
        """
        :param extra: Something to read.
        :return: Why it is not offered now, ``None`` when it is.
        """
        if extra.needed_by is None:
            return AbsenceReason.NOTHING_NEEDS_IT
        needed_name = WorkReferenceText().caseless_name_of(reference=extra.needed_by)
        if needed_name in self.dependencies.over_names:
            return AbsenceReason.NOTHING_NEEDS_IT
        if not self.dependencies.is_next(work_name=needed_name):
            return AbsenceReason.COMES_BEFORE_LATER_WORK
        if extra.summary_url is None:
            return AbsenceReason.SUMMARY_IS_MISSING
        return None

    def answer_owed_about(self, *, work_name: str) -> HeldWork | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The answer given elsewhere that decides about it, ``None`` without one.
        """
        return self.held.entry_about(
            work_name=work_name,
            goal_identifiers=frozenset(
                goal.identifier
                for goal in self.aims.goals_by_work_name.get(work_name, ())
            ),
        )

    def is_over(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: Whether the owner ended it, or it was seen to be merged or finished.
        """
        return (
            work_name in self.verdicts.by_work_name
            or work_name in self.done_day_by_work_name
            or self._is_seen_over(work_name)
        )

    def _is_seen_over(self, work_name: str) -> bool:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: Whether it was seen to be merged or finished.
        """
        observed = self.observations.work_by_name.get(work_name)
        return self.aims.certain_end_of(work_name=work_name) is not None or (
            observed is not None
            and observed.pull_request is not None
            and observed.pull_request.was_merged
        )

    def is_awaited_over(self, *, put_off: SnoozedWork) -> bool:
        """
        :param put_off: Work put off until something else happened.
        :return: Whether the other work the owner confirmed is over.
        """
        condition = put_off.returns_after
        return (
            condition is not None
            and condition.work is not None
            and self.is_over(
                work_name=WorkReferenceText().caseless_name_of(reference=condition.work)
            )
        )

    @cached_property
    def names_waiting_by_awaited_name(self) -> dict[str, tuple[str, ...]]:
        """
        The work the owner put off until other work is over, by the name of that other
        work; none once it is.
        """
        waiting: defaultdict[str, tuple[str, ...]] = defaultdict(tuple)
        for work_name in dict.fromkeys(
            put_off.work_name for put_off in self.snoozed.works
        ):
            condition = self.snoozed.last_about(work_name=work_name).returns_after
            if condition is None or condition.work is None:
                continue
            awaited_name = WorkReferenceText().caseless_name_of(
                reference=condition.work
            )
            if not self.is_over(work_name=awaited_name):
                waiting[awaited_name] += (work_name,)
        return dict(waiting)

    def names_waiting_for(self, *, work_name: str) -> frozenset[str]:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: The work put off until it is over, and what was put off until that is;
            it is among them itself where each waits for the next in a circle.
        """
        reached: set[str] = set()
        open_names = [work_name]
        while open_names:
            waiting = self.names_waiting_by_awaited_name.get(open_names.pop(), ())
            open_names += [name for name in waiting if name not in reached]
            reached.update(waiting)
        return frozenset(reached)

    @cached_property
    def title_by_work_name(self) -> dict[str, str]:
        """
        What each piece of work is, in the owner's plain words where they gave any.
        """
        return {
            **{
                observed.work_name: observed.title
                for observed in self.observations.works
                if observed.title is not None
            },
            **{
                WorkReferenceText().caseless_name_of(
                    reference=extra.reference
                ): extra.title
                for extra in self.extra_work.works
            },
            **{
                correction.work_name: correction.plain_title
                for correction in self.corrections.corrections
                if correction.plain_title is not None
            },
        }

    @cached_property
    def dependencies(self) -> WorkDependencies:
        """
        What each piece of work cannot start before.
        """
        return WorkDependencies(
            observations=self.observations,
            extra_work=self.extra_work,
            put_off_names_by_awaited_name=self.names_waiting_by_awaited_name,
            over_names=frozenset(
                (
                    *self.verdicts.by_work_name,
                    *self.done_day_by_work_name,
                    *filter(self._is_seen_over, self.observations.work_by_name),
                    *(
                        correction.work_name
                        for correction in self.corrections.corrections
                        if correction.set_aside is not None
                        and correction.set_aside.reason is not SetAsideReason.DEFERRED
                    ),
                )
            ),
        )

    @cached_property
    def step_names_by_goal(self) -> dict[Goal, tuple[str, ...]]:
        """
        The work of each goal the owner goes after in the order to do it, each piece
        directly after what it still waits for.
        """
        return {
            goal: self.dependencies.steps_to(work_names=goal.work_names)
            for goal in self.goals.goals
            if goal.state is GoalState.ACTIVE
        }

    def goals_stepped_to(self, *, work_name: str, day: date) -> tuple[Goal, ...]:
        """
        :param work_name: A piece of work, its name in lower case.
        :param day: The day it is looked at.
        :return: The goals aimed at then that it is a step of, in the file's order.
        """
        return tuple(
            goal
            for goal, step_names in self.step_names_by_goal.items()
            if goal.is_aimed_at_on(day=day) and work_name in step_names
        )

    def _goal_work_waiting_for(
        self, *, work_name: str, goals: tuple[Goal, ...], titles: dict[str, str]
    ) -> str | None:
        """
        :param work_name: A piece of work, its name in lower case.
        :param goals: The goals it is a step of.
        :param titles: The title of each task by the name of its work.
        :return: What the first step is that cannot start before it, of the goal due
            first; ``None`` when a goal names the work itself.
        """
        if not goals or any(work_name in goal.work_names for goal in goals):
            return None
        first_due = min(goals, key=lambda goal: goal.deadline)
        waiting_name = next(
            step_name
            for step_name in self.step_names_by_goal[first_due]
            if work_name in self.dependencies.names_waited_for.get(step_name, ())
        )
        return self._title_of(work_name=waiting_name, titles=titles)

    def _title_of(self, *, work_name: str, titles: dict[str, str]) -> str:
        """
        :param work_name: A piece of work, its name in lower case.
        :param titles: The title of each task by the name of its work.
        :return: What it is, its name where nothing says.
        """
        return titles.get(work_name) or self.title_by_work_name.get(
            work_name, work_name
        )

    @cached_property
    def not_needed_by_work_name(self) -> dict[str, NotNeededAnswer]:
        """
        What the owner said their work goes on without and nothing spoke for since: no
        problem it solves was met again, they never said that they want it after all.
        """
        solved_ids_by_name = {
            work_name: {
                problem_id
                for benefit in benefits
                for problem_id in benefit.solved_problem_ids
            }
            for work_name, benefits in self._judged_by_work_name.items()
        }
        needed_strengths = (NeedStrength.BLOCKED, NeedStrength.WOULD_HAVE_HELPED)
        in_effect = {}
        for answer in self.page_answers.not_needed:
            solved_ids = solved_ids_by_name.get(answer.work_name, set())
            wanted_on = self.page_answers.last_day_wanted(work_name=answer.work_name)
            commitment = self.commitments.by_work_name.get(answer.work_name)
            later_signs = (
                wanted_on,
                None if commitment is None else commitment.given_at.date(),
                *(
                    occurrence.day
                    for problem in self.problems.problems
                    if problem.identifier in solved_ids
                    for occurrence in problem.real_occurrences
                    if occurrence.strength in needed_strengths
                ),
            )
            if all(sign is None or sign <= answer.day for sign in later_signs):
                in_effect[answer.work_name] = answer
        return in_effect

    @cached_property
    def done_day_by_work_name(self) -> dict[str, date]:
        """
        The day the owner finished each piece of work, by its name in lower case, unless
        its pull request is open or they said later that the work is.
        """
        return {
            work_name: done_on
            for work_name, done_on in self.work_log.finished_day_by_work_name.items()
            if not self._has_open_pull_request(work_name=work_name)
            and (
                (correction := self.correction_by_work_name.get(work_name)) is None
                or correction.still_open_on is None
                or correction.still_open_on <= done_on
            )
        }

    def _has_open_pull_request(self, *, work_name: str) -> bool:
        """
        :param work_name: A piece of work, its name in lower case.
        :return: Whether its pull request was seen to be open still.
        """
        observed = self.observations.work_by_name.get(work_name)
        return observed is not None and observed.has_open_pull_request

    def _open_extra_work(self, *, day: date) -> Iterator[ExtraWork]:
        """
        :param day: The day of the list.
        :return: The extra work neither done, lapsed nor set aside.
        """
        for task in self.extra_work.tasks:
            work_name = WorkReferenceText().caseless_name_of(
                reference=task.work_reference
            )
            correction = self.correction_by_work_name.get(work_name)
            if (
                work_name in self.done_day_by_work_name
                or task.extra.has_lapsed_on(day=day)
                or (correction is not None and correction.set_aside is not None)
                or work_name in self.verdicts.by_work_name
            ):
                continue
            yield task.extra

    def _names_waiting_for_owner(self, *, day: date) -> frozenset[str]:
        """
        :param day: The day of the list.
        :return: The name of each piece of work open extra work unblocks.
        """
        return frozenset(
            WorkReferenceText().caseless_name_of(reference=waiting)
            for extra in self._open_extra_work(day=day)
            for waiting in extra.unblocks
        )

    @property
    def missing_problem_ids(self) -> tuple[str, ...]:
        """
        Each problem a benefit judgement names that :attr:`problems` lacks.
        """
        known = {problem.identifier for problem in self.problems.problems}
        return tuple(
            dict.fromkeys(
                problem_id
                for benefit in self.benefits.judgements
                for problem_id in benefit.solved_problem_ids
                if problem_id not in known
            )
        )

    def findings_about_work_not_ready(
        self,
        *,
        tasks: Iterable[WorkTask],
        waiting: Iterable[WaitingWork],
        day: date,
    ) -> tuple[DatedWorkNotReady | ReferencesNotReady, ...]:
        """
        :param tasks: Everything the owner can do now.
        :param waiting: The work that waits on someone else.
        :param day: The day they are done on, which preferences may have ended by.
        :return: A finding for each correction with a deadline that is about none of
            them, the nearest first, then one for each file with other such names; an
            issue among *waiting* is no such name.
        """
        references = [task.work_reference for task in tasks]
        work_names = {
            WorkReferenceText().caseless_name_of(reference=reference)
            for reference in references
        }
        plan_names = {
            PlanReferenceText().caseless_name_holding(item=reference)
            for reference in references
            if isinstance(reference, ItemReference)
        }
        ready_names = work_names | plan_names
        judgements, corrections = (
            [given for given in inputs if given.work_name not in ready_names]
            for inputs in (self.benefits.judgements, self.corrections.corrections)
        )
        dated = [
            correction
            for correction in corrections
            if correction.deadline is not None
            and correction.set_aside is None
            and not correction.is_about_plan
        ]
        waiting_urls = {work.page_url.lower() for work in waiting}
        named_elsewhere = {
            *(correction.work_name for correction in dated),
            *(
                given.work_name
                for given in (*judgements, *corrections)
                if given.issue_url in waiting_urls
            ),
        }
        names_by_file = {
            **{
                file_name: [
                    given.written_name
                    for given in inputs
                    if given.work_name not in named_elsewhere
                ]
                for file_name, inputs in (
                    (self.benefits.file_name, judgements),
                    (self.corrections.file_name, corrections),
                )
            },
            self.preferences.file_name: [
                PlanReferenceText().write(owned=plan)
                for preference in self.preferences_on(day=day)
                for plan in preference.plans
                if PlanReferenceText().caseless_name_of(reference=plan)
                not in plan_names
            ],
        }
        return (
            *(
                DatedWorkNotReady(
                    work_name=correction.written_name,
                    deadline=correction.deadline,
                    day=day,
                )
                for correction in sorted(dated, key=lambda given: given.deadline)
            ),
            *(
                ReferencesNotReady(
                    file_name=file_name, names=tuple(dict.fromkeys(names))
                )
                for file_name, names in names_by_file.items()
                if names
            ),
        )

    def areas_of_waiting(
        self, *, waiting: Iterable[WaitingWork]
    ) -> tuple[str | None, ...]:
        """
        :param waiting: Work that waits on someone else.
        :return: The focus area each counts for by its correction, ``None`` where nothing
            says. A ranking names a waiting plan item by its pull request alone, so only
            an issue is found.
        """
        area_by_url = {
            correction.issue_url: correction.focus_area_name
            for correction in self.corrections.corrections
            if correction.issue_url is not None
        }
        return tuple(area_by_url.get(work.page_url.lower()) for work in waiting)

    def area_scope_under(self, *, policy: PriorityPolicy) -> AreaScope:
        """
        :param policy: The policy declaring the areas.
        :return: The rule giving each piece of work its areas.
        """
        scope = AreaScope(
            policy=policy,
            settings=self.settings,
            paper_experiment_names=frozenset(
                work_name
                for work_name, correction in self.correction_by_work_name.items()
                if correction.is_experiment_of_submitted_paper
            ),
        )
        if not self.served_parts.names_any_work:
            return scope
        phd_work = PhdWork(
            phd_area_name=scope.phd_area_name,
            served_parts=self.served_parts,
            aims=self.aims,
            extra_work=self.extra_work,
            dependencies=self.dependencies,
            title_by_work_name=self.title_by_work_name,
        )
        return replace(scope, phd_reasons_by_work_name=phd_work.reasons_by_work_name)

    def unplanned_work_under(self, *, scope: AreaScope) -> UnplannedWork:
        """
        :param scope: Which work counts for which area.
        :return: What the owner noted and the days they wrote on papers.
        """
        return UnplannedWork(
            notes=self.work_notes,
            paper_days=self.observations.paper_days,
            scope=scope,
        )

    def assess(
        self, *, tasks: Iterable[WorkTask], policy: PriorityPolicy, day: date
    ) -> tuple[AssessedTask, ...]:
        """
        :param tasks: What the owner can do now.
        :param policy: The policy judging them.
        :param day: The day they are assessed on, which preferences may have ended by.
        :return: Each task with what is known of it, in the same order.
        """
        judged_tasks = [
            JudgedTask.judged_by(policy=policy, task=task) for task in tasks
        ]
        middle_bucket = self._middle_size_bucket_of(
            tasks=[
                task
                for task in judged_tasks
                if not isinstance(task.associated_object, ExtraWorkTask)
            ],
            policy=policy,
        )
        area_scope = self.area_scope_under(policy=policy)
        titles = {
            WorkReferenceText().caseless_name_of(reference=task.work_reference): (
                self._correction_of(task=task).plain_title or task.title
            )
            for task in judged_tasks
        }
        return tuple(
            self._assess_one(
                task=task,
                policy=policy,
                area_scope=area_scope,
                middle_size_bucket=middle_bucket,
                day=day,
                titles=titles,
            )
            for task in judged_tasks
        )

    def _freed_work_of(
        self, *, task: WorkTask, day: date, titles: dict[str, str]
    ) -> FreedWork | None:
        """
        :param task: Something the owner could do.
        :param day: The day of the list.
        :param titles: The title of each task by the name of its work.
        :return: The most urgent of the work waiting for it that is due from *day* on.
        """
        if not isinstance(task, ExtraWorkTask):
            return None
        waiting = (
            FreedWork(
                title=titles.get(
                    WorkReferenceText().caseless_name_of(reference=reference),
                    WorkReferenceText().write(owned=reference),
                ),
                deadline=deadline,
            )
            for reference in task.extra.unblocks
            if (deadline := self._deadline_of(work=reference, day=day)) is not None
            and deadline >= day
        )
        return min(waiting, key=lambda freed: freed.deadline, default=None)

    def _work_freed_by(
        self, *, work_name: str, day: date, titles: dict[str, str]
    ) -> Iterator[UsefulWaitingWork]:
        """
        :param work_name: The work of a task that waits for the owner.
        :param day: The day of the list.
        :param titles: The title of each task by the name of its work.
        :return: What helps someone and only waits for that: what the owner put off for
            it, then the work of a goal whose plan names it.
        """
        put_off_names = self.names_waiting_by_awaited_name.get(work_name, ())
        goal_step_names = (
            step_name
            for goal, step_names in self.step_names_by_goal.items()
            if goal.is_aimed_at_on(day=day)
            for step_name in step_names
            if step_name not in self.dependencies.begun_names
            and work_name in self.dependencies.names_waited_for.get(step_name, ())
        )
        for waiting_name in dict.fromkeys((*put_off_names, *goal_step_names)):
            observed = self.observations.work_by_name.get(waiting_name)
            put_off = self.snoozed.last_about(work_name=waiting_name)
            known = observed or put_off
            if known is None or not self._would_go_on(work_name=waiting_name, day=day):
                continue
            benefits = tuple(
                benefit
                for benefit in self.benefits_of(work=known.work)
                if benefit.size is not BenefitSize.NONE
            )
            if benefits:
                yield UsefulWaitingWork(
                    title=self._title_of(work_name=waiting_name, titles=titles),
                    benefits=benefits,
                )

    def _would_go_on(self, *, work_name: str, day: date) -> bool:
        """
        :param work_name: A piece of work that waits for other work.
        :param day: The day of the list.
        :return: Whether nothing else keeps the owner from wanting it: it is neither
            over, held, dropped, blocked nor put off for another reason.
        """
        return (
            work_name not in self.dependencies.over_names
            and self._obstacle_to(work_name=work_name, day=day) is None
            and self._rest_reason_of(work_name=work_name, day=day)
            in (None, AbsenceReason.WAITS_FOR_OTHER_WORK)
            and self.aims.held_reason_of(work_name=work_name) is None
        )

    def _deadline_of(self, *, work: WorkReference, day: date) -> date | None:
        """
        :param work: A piece of work, whether or not a task holds it.
        :param day: The day of the list.
        :return: The last day it is of use, ``None`` when nothing says.
        """
        work_name = WorkReferenceText().caseless_name_of(reference=work)
        correction = self.correction_by_work_name.get(work_name)
        commitment = self.aims.commitment_of(work_name=work_name, day=day)
        days = (
            None if correction is None else correction.deadline,
            None if commitment is None else commitment.day,
            self.page_answers.confirmed_day_of(work_name=work_name),
        )
        return min((day for day in days if day is not None), default=None)

    def _middle_size_bucket_of(
        self, *, tasks: Iterable[JudgedTask], policy: PriorityPolicy
    ) -> SizeBucket:
        """
        :param tasks: Judged tasks.
        :param policy: The policy judging them.
        :return: The middle bucket of the sized ones that take any effort, of all of
            the policy's without any; the larger of two middle ones.
        """
        buckets = [
            bucket
            for task in tasks
            if not task.takes_no_effort
            and (bucket := self._known_size_bucket_of(task=task, policy=policy))
            is not None
        ] or policy.size_buckets
        return sorted(buckets, key=lambda bucket: bucket.points)[len(buckets) // 2]

    def usual_size_bucket_under(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        """
        :param policy: The policy naming the sizes, which may have changed since the
            finished work was looked at.
        :return: The bucket nearest to what finished work usually took, ``None`` while
            too little is finished.
        """
        usual_effort = self.effort.usual_effort
        if usual_effort is None:
            return None
        return min(
            policy.size_buckets,
            key=lambda bucket: abs(bucket.points - usual_effort.points),
        )

    def _known_size_bucket_of(
        self, *, task: JudgedTask, policy: PriorityPolicy
    ) -> SizeBucket | None:
        """
        :param task: A judged task.
        :param policy: The policy judging it.
        :return: The bucket the owner's correction or else the plan puts it in, ``None``
            when neither says.
        """
        bucket_name = self._correction_of(task=task).size_bucket_name
        if bucket_name is None:
            return task.size_bucket
        return policy.size_bucket_named(bucket_name=bucket_name)

    def size_bucket_of_observed(
        self, *, work: ObservedWork, policy: PriorityPolicy
    ) -> SizeBucket | None:
        """
        :param work: A piece of observed work that is no task.
        :param policy: The policy naming the sizes.
        :return: The bucket the owner's correction, else the lines it changed, else its
            plan puts it in, ``None`` when nothing says.
        """
        correction = self.correction_by_work_name.get(work.work_name)
        corrected_name = None if correction is None else correction.size_bucket_name
        if corrected_name is None and work.changed_line_count is not None:
            return policy.size_bucket_holding(
                changed_line_count=work.changed_line_count
            )
        return policy.size_bucket_named(bucket_name=corrected_name or work.size)

    def _correction_of(self, *, task: JudgedTask) -> Correction:
        """
        :param task: A judged task.
        :return: The owner's correction of it, one correcting nothing without any.
        """
        return self.correction_by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=task.work_reference),
            Correction(work=task.work_reference),
        )

    def _assess_one(
        self,
        *,
        task: JudgedTask,
        policy: PriorityPolicy,
        area_scope: AreaScope,
        middle_size_bucket: SizeBucket,
        day: date,
        titles: dict[str, str],
    ) -> AssessedTask:
        """
        :param task: A judged task.
        :param policy: The policy judging it.
        :param area_scope: The rule giving it its areas.
        :param middle_size_bucket: The middle bucket of the sized tasks.
        :param day: The day it is assessed on.
        :param titles: The title of each task by the name of its work.
        :return: The task with what is known of it.
        """
        correction = self._correction_of(task=task)
        work_name = WorkReferenceText().caseless_name_of(reference=task.work_reference)
        benefits = self.benefits_of(work=task.work_reference)
        solved_problem_ids = {
            problem_id
            for benefit in benefits
            for problem_id in benefit.solved_problem_ids
        }
        goals = self.goals_stepped_to(work_name=work_name, day=day)
        observed = self.observations.work_by_name.get(work_name)
        pull_request = self._open_pull_request_of(task=task, observed=observed)
        known_size_bucket = self._known_size_bucket_of(task=task, policy=policy)
        assumed_size_bucket = (
            self.usual_size_bucket_under(policy=policy) or middle_size_bucket
        )
        if pull_request is None and task.task_kind is TaskKind.REVIEW:
            assumed_size_bucket = assumed_size_bucket.for_review()
        if pull_request is not None:
            assumed_size_bucket = assumed_size_bucket.for_review()
            if (
                correction.size_bucket_name is None
                and pull_request.changed_line_count is not None
            ):
                known_size_bucket = policy.size_bucket_holding(
                    changed_line_count=pull_request.changed_line_count
                )
            if known_size_bucket is not None:
                known_size_bucket = known_size_bucket.for_review()
        priority_issue = self.priority_issue_by_work_name.get(work_name)
        assessed = AssessedTask(
            associated_object=task,
            size_buckets=policy.size_buckets,
            known_size_bucket=known_size_bucket,
            assumed_size_bucket=assumed_size_bucket,
            observed=observed,
            open_pull_request=pull_request,
            middle_size_bucket=middle_size_bucket,
            usual_effort=self.effort.usual_effort,
            correction=correction,
            counted_area_names=area_scope.areas_counted(
                judged_area_name=correction.focus_area_name,
                label=self.planned_area_of(
                    work=task.work_reference,
                    label=next(
                        iter(task.focus_area_names),
                        priority_issue and priority_issue.focus_area_name,
                    ),
                ),
                work_name=work_name,
            ),
            confirmed_day=self.page_answers.confirmed_day_of(work_name=work_name),
            phd_reasons=area_scope.phd_reasons_by_work_name.get(work_name, ()),
            benefits=benefits,
            benefits_only_shown=self.outside_benefits.only_shown_of(
                work_name=work_name
            ),
            solved_problems=tuple(
                problem
                for problem in self.problems.problems
                if problem.identifier in solved_problem_ids
            ),
            needs_told=self.problems.needs_told_of(work=task.work_reference),
            preferences_in_effect=self.preferences_on(day=day),
            titles_waiting=tuple(
                self._title_of(work_name=name, titles=titles)
                for name in self.names_waiting_by_awaited_name.get(work_name, ())
            ),
            issue=self._issue_of(task=task),
            priority_issue=priority_issue,
            freed_work=self._freed_work_of(
                task=task.associated_object, day=day, titles=titles
            ),
            absence_reason=self.absence_reason_of(task=task.associated_object, day=day),
            goals=goals,
            goal_work_waiting=self._goal_work_waiting_for(
                work_name=work_name, goals=goals, titles=titles
            ),
            commitment=self.aims.commitment_of(work_name=work_name, day=day),
            state=self.aims.state_of(
                work_name=work_name,
                goals=goals,
                is_begun=not task.associated_object.starts_new_work,
                day=day,
            ),
            observed_end=self.aims.end_of(work_name=work_name),
        )
        if assessed.absence_reason is not None:
            return assessed
        if (
            pull_request is not None
            and pull_request.waits_for_others
            and not pull_request.is_review_sent
        ):
            return replace(assessed, absence_reason=AbsenceReason.COLLEAGUES_TURN)
        if (
            (pull_request is not None and pull_request.waits_for_others)
            or (
                pull_request is None
                and assessed.task_kind is TaskKind.REVIEW
                and work_name in self.observations.names_reviewed
            )
            or self._was_step_done_lately(
                step=WorkStep(work_name=work_name, task_kind=assessed.task_kind),
                day=day,
            )
        ):
            return replace(assessed, absence_reason=AbsenceReason.STEP_DONE)
        if assessed.task_kind is TaskKind.BUILD:
            return assessed
        return replace(
            assessed,
            work_freed=tuple(
                self._work_freed_by(work_name=work_name, day=day, titles=titles)
            ),
        )

    def names_worked_on(self, *, day: date) -> frozenset[str]:
        """
        :param day: A day.
        :return: The name of each piece of work the owner did something for then, by
            their log or a review they sent.
        """
        return frozenset(
            name
            for name, days in self.work_log.days_by_work_name.items()
            if day in days
        ).union(
            *(
                review.names
                for review in self.observations.sent_reviews
                if review.day == day
            )
        )

    def _was_step_done_lately(self, *, step: WorkStep, day: date) -> bool:
        """
        :param step: A step.
        :param day: The day of the list.
        :return: Whether it was done so short ago that it is not offered again.
        """
        done_on = self.work_log.last_day_by_step.get(step)
        return done_on is not None and (day - done_on).days < self.days_a_step_rests

    @staticmethod
    def _open_pull_request_of(
        *, task: JudgedTask, observed: ObservedWork | None
    ) -> SeenPullRequest | None:
        """
        :param task: A task.
        :param observed: What was seen of its work, ``None`` when nothing was.
        :return: Its open pull request, ``None`` when none was seen or something else
            than the pull request says what the owner does.
        """
        if isinstance(task.associated_object, OutsideWorkTask):
            return None
        if isinstance(task.associated_object, OpenPullRequestTask):
            return task.associated_object.pull_request
        if observed is None or not observed.has_open_pull_request:
            return None
        return observed.pull_request

    def _issue_of(self, *, task: JudgedTask) -> DescribedIssue | None:
        """
        :param task: A task.
        :return: The issue it takes, ``None`` for a plan item or an issue the private
            folder does not describe.
        """
        reference = task.work_reference
        if not isinstance(reference, IssueReference):
            return None
        return self.issues.by_url.get(
            reference.repository.issue_url(number=reference.number).lower()
        )
