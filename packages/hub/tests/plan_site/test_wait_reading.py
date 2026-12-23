"""
Tests for :mod:`basstler.plan_site.wait_reading`: the plans, pull requests and branches
of a repository read together.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.github.repository import PullRequestReference
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.model import PlanDocument
from basstler.plan_site.wait_reading import FetchedBranches, WaitReader
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, PriorityPolicyFile
from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.endless_waits import (
    REPOSITORY,
    pull_request_records,
    read_waits,
)
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource


def reader_of(*, directory: Path) -> WaitReader:
    """
    :param directory: An empty directory, one part of which stands in for GitHub.
    :return: A reader of the dataset's repository there.
    """
    scratch = directory / "scratch"
    scratch.mkdir()
    return WaitReader(
        repository=REPOSITORY,
        notes_repository=REPOSITORY,
        notes_branch_name=PersonalNotesSetting.BRANCH.default,
        pull_requests=RecordedPullRequestSource(
            records={
                PullRequestReference(repository=REPOSITORY, number=number): record
                for number, record in pull_request_records().items()
            }
        ),
        scratch=scratch,
        remote_root=(directory / "remotes").as_posix(),
    )


def publish_plans(*, directory: Path, files: dict[Path, str]) -> None:
    """
    Publish the dataset's plans as the notes of its repository.

    :param directory: Where :func:`reader_of` reads.
    :param files: What the notes hold beside the plans.
    """
    plans = DatasetLocation.ENDLESS_WAITS_PLANS.value
    publish_notes(
        directory / "remotes",
        REPOSITORY,
        {
            path.relative_to(plans): TextFile(path=path).read()
            for path in plans.glob(f"*/{PlanDocument.MANIFEST}")
        }
        | files,
    )


def test_the_plans_of_the_notes_branch_are_followed(tmp_path: Path):
    """
    The items read from the branch are the ones its plans hold, and the branch itself is
    among those whose last commit is known.
    """
    publish_plans(directory=tmp_path, files={})
    waits = reader_of(directory=tmp_path).read_waits()
    assert waits.open_items == read_waits().open_items
    assert set(waits.activity.last_commit_times) == {
        PersonalNotesSetting.BRANCH.default
    }


def test_the_owners_limit_is_read_beside_the_plans(tmp_path: Path):
    """
    The policy the hub ranks by also says when to start nothing new.
    """
    policy_text = TextFile(path=PriorityPolicyFile.EVERY_SECTION.value).read()
    publish_plans(
        directory=tmp_path,
        files={Path(RecommenderProjectLocation.PRIORITY_POLICY.name): policy_text},
    )
    assert (
        reader_of(directory=tmp_path).read_awaiting_review_limit()
        == PriorityPolicy.from_yaml(text=policy_text).awaiting_review_limit
    )


def test_notes_without_a_policy_set_no_limit(tmp_path: Path):
    """
    An owner who wrote no policy is not held to one.
    """
    publish_plans(directory=tmp_path, files={})
    assert reader_of(directory=tmp_path).read_awaiting_review_limit() is None


def test_a_repository_without_a_notes_branch_is_refused(tmp_path: Path):
    """
    No plans read is never the same as no waits.
    """
    with pytest.raises(NotesBranchUnavailableError):
        reader_of(directory=tmp_path).read_waits()


# %% the conflicts


def test_git_decides_which_branches_conflict(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    A branch conflicts when merging what was fetched does, whatever a label says.
    """
    shared_file = fork_checkout.publish_conflicting_feature()
    directory = tmp_path / "branches"
    directory.mkdir()
    conflicts = FetchedBranches.fetch(
        remote_url=fork_checkout.git.configured_remote_url(remote=RemoteName.ORIGIN),
        directory=directory,
    ).conflicts
    assert conflicts.conflicting_paths(
        base=StackBranch.BASE, head=StackBranch.FEATURE
    ) == (shared_file,)
    assert not conflicts.conflicting_paths(base=StackBranch.BASE, head=StackBranch.BASE)
