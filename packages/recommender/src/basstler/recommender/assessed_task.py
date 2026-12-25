"""
What the policy and the owner's private inputs say together about each task: the area it
counts for, whom it helps, and whether it is listed at all.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path

from krrood.patterns.role import Role

from basstler.github.repository import IssueReference
from basstler.plan.dependencies import ItemReference
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import (
    CorrectionNamesNoSizeBucket,
    DatedWorkNotReady,
    PrivateFolderMissing,
    ReferencesNotReady,
    UndeclaredFocusArea,
)
from basstler.recommender.locations import PrivateInputFile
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
    OccurrenceOrigin,
    Preference,
    Preferences,
    Problem,
    ProblemOccurrence,
    Problems,
    SetAsideReason,
    WorkLog,
)
from basstler.recommender.work_ranker import JudgedTask
from basstler.recommender.work_reference import PlanReferenceText, WorkReferenceText
from basstler.recommender.work_task import WaitingWork, WorkTask

# %% one task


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
    The bucket the task counts as when nothing sizes it.
    """

    correction: Correction
    """
    The owner's correction of the task, one correcting nothing when there is none.
    """

    benefits: tuple[BenefitJudgement, ...]
    """
    The benefits judged so far; a beneficiary without one is unknown.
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

    @property
    def focus_area_name(self) -> str | None:
        """
        The one area the task counts for, ``None`` when nothing says.
        """
        return self.correction.focus_area_name or next(
            iter(self.focus_area_names), None
        )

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
        What the task takes, from 0 for none to 1 for the largest size bucket.
        """
        return self.ledger_points / self.size_buckets[-1].points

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
        ) and self.title.startswith(NewPlanTrackingIssue.title_opening)

    @property
    def set_aside_reason(self) -> SetAsideReason | None:
        """
        Why the owner's correction leaves the task out, ``None`` when it does not.
        """
        set_aside = self.correction.set_aside
        return None if set_aside is None else set_aside.reason

    @property
    def is_never_listed(self) -> bool:
        """
        Whether the task is no work or its owner set it aside.
        """
        return self.tracks_plan or self.set_aside_reason is not None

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
    def helps_nobody(self) -> bool:
        """
        Whether every beneficiary is known to get nothing from the task.
        """
        return all(
            size is BenefitSize.NONE for size in self.sizes_by_beneficiary.values()
        )

    @property
    def is_usefulness_open(self) -> bool:
        """
        Whether the task helps nobody it was judged for, and may help someone else.
        """
        return not self.is_known_useful and not self.helps_nobody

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
        :return: What the folder's files hold.
        """
        if not folder.is_dir():
            raise PrivateFolderMissing(folder=folder)
        return cls(
            problems=Problems.read_from(folder=folder),
            benefits=BenefitJudgements.read_from(folder=folder),
            corrections=Corrections.read_from(folder=folder),
            preferences=Preferences.read_from(folder=folder),
            work_log=WorkLog.read_from(folder=folder),
            issues=DescribedIssues.read_from(folder=folder),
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

    @cached_property
    def correction_by_work_name(self) -> dict[str, Correction]:
        """
        Each correction by its :attr:`~HasWorkReference.work_name`.
        """
        return {
            correction.work_name: correction
            for correction in self.corrections.corrections
        }

    @cached_property
    def benefits_by_work_name(self) -> dict[str, tuple[BenefitJudgement, ...]]:
        """
        The judgements of each piece of work by its :attr:`~HasWorkReference.work_name`.
        """
        benefits: defaultdict[str, tuple[BenefitJudgement, ...]] = defaultdict(tuple)
        for benefit in self.benefits.judgements:
            benefits[benefit.work_name] += (benefit,)
        return dict(benefits)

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
        judgements, corrections = (
            [given for given in inputs if given.work_name not in work_names]
            for inputs in (self.benefits.judgements, self.corrections.corrections)
        )
        dated = [
            correction
            for correction in corrections
            if correction.deadline is not None and correction.set_aside is None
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
                for preference in self.preferences.in_effect_on(day=day)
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
        middle_bucket = self._middle_size_bucket_of(tasks=judged_tasks, policy=policy)
        return tuple(
            self._assess_one(
                task=task, policy=policy, assumed_size_bucket=middle_bucket, day=day
            )
            for task in judged_tasks
        )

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
        assumed_size_bucket: SizeBucket,
        day: date,
    ) -> AssessedTask:
        """
        :param task: A judged task.
        :param policy: The policy judging it.
        :param assumed_size_bucket: The bucket it counts as when nothing sizes it.
        :param day: The day it is assessed on.
        :return: The task with what is known of it.
        """
        benefits = self.benefits_by_work_name.get(
            WorkReferenceText().caseless_name_of(reference=task.work_reference), ()
        )
        solved_problem_ids = {
            problem_id
            for benefit in benefits
            for problem_id in benefit.solved_problem_ids
        }
        return AssessedTask(
            associated_object=task,
            size_buckets=policy.size_buckets,
            known_size_bucket=self._known_size_bucket_of(task=task, policy=policy),
            assumed_size_bucket=assumed_size_bucket,
            correction=self._correction_of(task=task),
            benefits=benefits,
            solved_problems=tuple(
                problem
                for problem in self.problems.problems
                if problem.identifier in solved_problem_ids
            ),
            preferences_in_effect=self.preferences.in_effect_on(day=day),
            issue=self._issue_of(task=task),
        )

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
