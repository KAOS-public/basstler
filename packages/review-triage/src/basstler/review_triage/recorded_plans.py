"""
The code modification plans a commit can record having applied, and reading which ones a
pull request's commits record.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.class_property import classproperty
from basstler.code_modification.actions import PlanBuilder
from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum
from basstler.git_vocabulary.option import GitOption
from basstler.code_modification.source_tree import SourceTree
from basstler.git.commands import CommitTrailer
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.package_map import Distribution
from basstler.review_triage.exceptions import UnknownRecordedPlanError
from basstler.review_triage.workspace_packages import WorkspacePackagesPlan

# %% the plans


@dataclass(frozen=True, kw_only=True)
class ReplayablePlan:
    """
    A code modification plan the triage rebuilds on a pull request's base and replays.
    """

    recorded_name: str
    """
    The name a commit records the plan under.
    """

    builder: PlanBuilder[SourceTree] = field(hash=False)
    """
    Builds the plan for the tree it is replayed on.
    """


class RecordedPlan(ReplayablePlan, DataclassInstanceEnum):
    """
    The plans a commit can record having applied.
    """

    WORKSPACE_PACKAGES = ReplayablePlan(
        recorded_name="workspace-packages", builder=WorkspacePackagesPlan()
    )
    """
    Splits the single package into a directory per distribution.
    """

    @classmethod
    def named(cls, *, name: str) -> RecordedPlan:
        """
        :param name: A plan's name.
        :return: The plan of that name.
        :raises UnknownRecordedPlanError: If no plan has that name.
        """
        plan = next((plan for plan in cls if plan.recorded_name == name), None)
        if plan is None:
            raise UnknownRecordedPlanError(
                plan_name=name,
                known_names=tuple(plan.recorded_name for plan in cls),
            )
        return plan


# %% the records


@dataclass(frozen=True, kw_only=True)
class PlanRecord:
    """
    A commit's record of a plan it applied.
    """

    revision: Revision
    """
    The commit, resolved or not.
    """

    plan: RecordedPlan
    """
    The plan it applied.
    """

    release: str | None = None
    """
    The version of basstler that applied the plan, ``None`` when the record does not
    say.
    """

    @classproperty
    def release_prefix(cls) -> str:
        """
        What precedes the release in a trailer, as a requirement on basstler.
        """
        return f"{Distribution.META_PACKAGE}=="

    @classproperty
    def separator(cls) -> str:
        """
        What separates the commit from the plan's name in an argument.
        """
        return "="

    @classmethod
    def from_argument(cls, *, argument: str) -> PlanRecord:
        """
        :param argument: A record as ``commit=plan``.
        :return: The record the argument makes.
        :raises ValueError: If the argument lacks the separator.
        :raises UnknownRecordedPlanError: If it names no known plan.
        """
        commit, name = argument.split(cls.separator, 1)
        return cls(
            revision=UnresolvedRevision(expression=commit),
            plan=RecordedPlan.named(name=name),
        )

    @classmethod
    def recorded_in(cls, *, commits: CommitRange) -> tuple[PlanRecord, ...]:
        """
        :param commits: A range of commits.
        :return: The plans the messages of its commits name in :attr:`CommitTrailer.CODE_MODIFICATION_PLAN`,
            each as its name and optionally the release that applied it, newest commit
            first.
        :raises UnknownRecordedPlanError: If a trailer names no known plan.
        """
        listing = commits.git.run(
            GitSubcommand.LOG,
            GitOption.FORMAT.join_value(
                value=f"%H%x1f%(trailers:key={CommitTrailer.CODE_MODIFICATION_PLAN},valueonly,separator=%x1f)"
            ),
            f"{commits.base_commit}..{commits.head_commit}",
        )
        return tuple(
            cls.from_trailer(commit=GitCommit(object_hash=commit), value=value)
            for commit, *values in (line.split("\x1f") for line in listing.splitlines())
            for value in values
            if value.strip()
        )

    @classmethod
    def from_trailer(cls, *, commit: GitCommit, value: str) -> PlanRecord:
        """
        :param commit: The commit whose message holds the trailer.
        :param value: The trailer's value: a plan's name, then optionally
            :attr:`release_prefix` and the release.
        :return: The record the trailer makes.
        :raises UnknownRecordedPlanError: If it names no known plan.
        """
        name, *requirement = value.split()
        release = next(
            (
                word.removeprefix(cls.release_prefix)
                for word in requirement
                if word.startswith(cls.release_prefix)
            ),
            None,
        )
        return cls(revision=commit, plan=RecordedPlan.named(name=name), release=release)
