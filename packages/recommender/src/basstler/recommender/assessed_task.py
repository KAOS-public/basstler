"""
What the policy and the owner's private inputs say together about each task: the area it
counts for, whom it helps, and whether it is listed at all.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from krrood.patterns.role import Role

from basstler.github.repository import IssueReference
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.plan.work_classification import WorkKind
from basstler.recommender.exceptions import (
    CorrectionNamesNoSizeBucket,
    PrivateFolderMissing,
    UndeclaredFocusArea,
)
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
    HasWorkReference,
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
from basstler.recommender.work_task import WorkTask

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
        Whether the task's points say what it takes: it is sized, or takes no effort.
        """
        return self.takes_no_effort or self.size_bucket is not None

    @property
    def ledger_points(self) -> int:
        """
        What the task counts towards a day or a week, the smallest bucket's points when
        its effort is unknown.
        """
        return self.points if self.is_effort_known else self.size_buckets[0].points

    @property
    def effort(self) -> float | None:
        """
        What the task takes, from 0 for none to 1 for the largest size bucket, ``None``
        when it is unknown.
        """
        if not self.is_effort_known:
            return None
        return self.points / self.size_buckets[-1].points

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
                    declared_bucket_names=tuple(
                        bucket.name for bucket in policy.size_buckets
                    ),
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

    def assess(
        self, *, tasks: Iterable[WorkTask], policy: PriorityPolicy, day: date
    ) -> tuple[AssessedTask, ...]:
        """
        :param tasks: What the owner can do now.
        :param policy: The policy judging them.
        :param day: The day they are assessed on, which preferences may have ended by.
        :return: Each task with what is known of it, in the same order.
        """
        return tuple(
            self._assess_one(task=task, policy=policy, day=day) for task in tasks
        )

    def _assess_one(
        self, *, task: WorkTask, policy: PriorityPolicy, day: date
    ) -> AssessedTask:
        """
        :param task: Something the owner can do now.
        :param policy: The policy judging it.
        :param day: The day it is assessed on.
        :return: The task with what is known of it.
        """
        correction = next(
            iter(self._about(task=task, inputs=self.corrections.corrections)),
            Correction(work=task.work_reference),
        )
        judged = JudgedTask.judged_by(policy=policy, task=task)
        if correction.size_bucket_name is not None:
            judged.size_bucket = policy.size_bucket_named(
                bucket_name=correction.size_bucket_name
            )
        benefits = self._about(task=task, inputs=self.benefits.judgements)
        solved_problem_ids = {
            problem_id
            for benefit in benefits
            for problem_id in benefit.solved_problem_ids
        }
        return AssessedTask(
            associated_object=judged,
            size_buckets=policy.size_buckets,
            correction=correction,
            benefits=benefits,
            solved_problems=tuple(
                problem
                for problem in self.problems.problems
                if problem.identifier in solved_problem_ids
            ),
            preferences_in_effect=self.preferences.in_effect_on(day=day),
            issue=self._issue_of(task=task),
        )

    @staticmethod
    def _about[Input: HasWorkReference](
        *, task: WorkTask, inputs: tuple[Input, ...]
    ) -> tuple[Input, ...]:
        """
        :param task: A task.
        :param inputs: The inputs of one kind.
        :return: Those about the task's work.
        """
        return tuple(given for given in inputs if given.work == task.work_reference)

    def _issue_of(self, *, task: WorkTask) -> DescribedIssue | None:
        """
        :param task: A task.
        :return: The issue it takes, ``None`` for a plan item or an issue the private
            folder does not describe.
        """
        reference = task.work_reference
        if not isinstance(reference, IssueReference):
            return None
        return self.issues.by_url.get(
            reference.repository.issue_url(number=reference.number)
        )
