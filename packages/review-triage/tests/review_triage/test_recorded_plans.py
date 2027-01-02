"""
Reading the code modification plans a commit records having applied.
"""

from __future__ import annotations

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commands import CommitTrailer
from basstler.git.commit_range import CommitRange
from basstler.git.revision import UnresolvedRevision
from basstler.review_triage.exceptions import UnknownRecordedPlanError
from basstler.review_triage.recorded_plans import PlanRecord, RecordedPlan
from basstler_testing.scratch_repository import ScratchRepository

# %% records named on the command line


def test_a_record_names_the_commit_and_the_plan_it_applied() -> None:
    """
    A record names the commit and the plan it applied.
    """
    argument = (
        f"abc123{PlanRecord.separator}{RecordedPlan.WORKSPACE_PACKAGES.recorded_name}"
    )
    assert PlanRecord.from_argument(argument=argument) == PlanRecord(
        revision=UnresolvedRevision(expression="abc123"),
        plan=RecordedPlan.WORKSPACE_PACKAGES,
    )


def test_a_record_naming_an_unknown_plan_is_refused() -> None:
    """
    A record naming an unknown plan is refused.
    """
    with pytest.raises(UnknownRecordedPlanError):
        PlanRecord.from_argument(argument=f"abc123{PlanRecord.separator}unknown")


# %% records in commit messages


def test_a_commit_records_the_plan_it_applied_in_a_trailer(
    scratch_repository: ScratchRepository,
) -> None:
    """
    A commit records the plan it applied in a trailer.
    """
    scratch_repository.write(relative_path="file.txt", content="base\n")
    scratch_repository.commit_everything(message="base")
    base_commit = scratch_repository.git.commit_at(revision=UnresolvedRevision.head)
    scratch_repository.write(relative_path="file.txt", content="head\n")
    release = "1.2.3"
    scratch_repository.commit_everything(
        message=f"Split the package\n\n{CommitTrailer.CODE_MODIFICATION_PLAN}: "
        f"{RecordedPlan.WORKSPACE_PACKAGES.recorded_name} "
        f"{PlanRecord.release_prefix}{release}"
    )
    head_commit = scratch_repository.git.commit_at(revision=UnresolvedRevision.head)
    commits = CommitRange(
        git=scratch_repository.git,
        end_commits=BaseAndHead(base=base_commit, head=head_commit),
    )
    assert PlanRecord.recorded_in(commits=commits) == (
        PlanRecord(
            revision=head_commit, plan=RecordedPlan.WORKSPACE_PACKAGES, release=release
        ),
    )
