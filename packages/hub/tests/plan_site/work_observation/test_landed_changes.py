"""
Tests for basstler.plan_site.work_observation.landed_changes: which merges are pull
requests, whose they are and what each one took.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from types import MappingProxyType

import pytest

from basstler.github.account import GitHubAccount
from basstler.github.repository import Repository
from basstler.plan_site.work_observation.commit_history import CommitHistory
from basstler.plan_site.work_observation.landed_changes import (
    LandedChangeReading,
    PullRequestMerge,
)
from basstler.recommender.owner_identity import MergeCredit, OwnerIdentity
from basstler.recommender.priority_policy import WorkMatcher
from basstler.recommender.work_past import LandedChange, WorkGroup, WorkGrouping

from .dated_repository import DEFAULT_BRANCH, DatedRepository

BEGUN = date(2030, 1, 7)
"""
The day the repository begins.
"""

WRITTEN = BEGUN + timedelta(days=3)
"""
The day a branch is worked on.
"""

MERGED = BEGUN + timedelta(days=5)
"""
The day it is merged.
"""

ROBOT = Repository(owner="team", name="robot")
"""
The repository of the merges.
"""

NOBODY = OwnerIdentity()
"""
An owner whose commits are not known.
"""


@pytest.fixture
def robot(tmp_path: Path) -> DatedRepository:
    """
    :return: A repository with one file of ten lines on its default branch.
    """
    repository = DatedRepository.create_under(remote_root=tmp_path, repository=ROBOT)
    repository.commit(
        subject="Begin",
        day=BEGUN,
        files={Path("arm.py"): lines(prefix="arm", count=10)},
    )
    return repository


def lines(*, prefix: str, count: int) -> str:
    """
    :param prefix: How each line begins.
    :param count: How many lines.
    :return: A file's text, no two lines alike.
    """
    return "".join(f"{prefix} {number}\n" for number in range(count))


def merged_changes(
    *,
    repository: DatedRepository,
    tool_path_patterns: tuple[str, ...] = (),
    branch_owner_names: frozenset[str] | None = None,
    owner: OwnerIdentity = NOBODY,
    opener_by_number: Mapping[int, GitHubAccount] = MappingProxyType({}),
) -> tuple[LandedChange, ...]:
    """
    :param repository: The repository.
    :param tool_path_patterns: Where the owner's tools are in it.
    :param branch_owner_names: See :attr:`LandedChangeReading.branch_owner_names`.
    :param owner: Whose commits are looked for.
    :param opener_by_number: See :attr:`LandedChangeReading.opener_by_number`.
    :return: What was merged into its default branch.
    """
    matchers = (
        (WorkMatcher(path_patterns=tool_path_patterns),) if tool_path_patterns else ()
    )
    return LandedChangeReading(
        repository=repository.repository,
        git=repository.git,
        history=CommitHistory.read_from(
            git=repository.git, default_reference=DEFAULT_BRANCH
        ),
        grouping=WorkGrouping(tools_area_name="tooling", tool_matchers=matchers),
        branch_owner_names=branch_owner_names,
        owner=owner,
        opener_by_number=opener_by_number,
    ).changes()


# %% which commits merge a pull request


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        (
            "Merge pull request #12 from someone/fix/the-arm",
            PullRequestMerge(
                pull_request_number=12, owner_name="someone", branch_name="fix/the-arm"
            ),
        ),
        (
            "Merge #12: Fix the arm",
            PullRequestMerge(pull_request_number=12, owner_name=None, branch_name=None),
        ),
        ("Merge branch 'main' into fix/the-arm", None),
        ("Fix the arm (#12)", None),
    ],
)
def test_a_subject_says_which_pull_request_it_merged(subject, expected):
    """
    GitHub's own subject names the branch, the short one does not.
    """
    assert PullRequestMerge.named_in(subject=subject) == expected


# %% what a merged pull request took


def test_a_merge_took_the_lines_a_person_wrote(robot: DatedRepository):
    """
    A lock file, recorded data and lines moved to another file count nothing.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(
        subject="Write the grip",
        day=WRITTEN,
        files={
            Path("arm.py"): "",
            Path("moved.py"): lines(prefix="arm", count=10),
            Path("grip.py"): lines(prefix="grip", count=7),
            Path("uv.lock"): lines(prefix="lock", count=50),
            Path("tests/dataset/grip.py"): lines(prefix="data", count=50),
        },
    )
    robot.merge_pull_request(number=3, branch_name="grip", day=MERGED)

    (change,) = merged_changes(repository=robot)

    assert change.hand_written_line_count == 7
    assert (change.pull_request_number, change.branch_name) == (3, "grip")
    assert change.began_at.date() == change.last_written_at.date() == WRITTEN
    assert change.landed_at.date() == MERGED
    assert change.commit_day_count == 1


def test_lines_after_one_without_a_line_break_count_too(robot: DatedRepository):
    """
    Git says so between the line removed and the lines added.
    """
    robot.commit(subject="Begin the grip", day=BEGUN, files={Path("grip.py"): "old"})
    robot.start_branch(branch_name="grip")
    robot.commit(
        subject="Write the grip",
        day=WRITTEN,
        files={Path("grip.py"): lines(prefix="grip", count=7)},
    )
    robot.merge_pull_request(number=3, branch_name="grip", day=MERGED)

    (change,) = merged_changes(repository=robot)

    assert change.hand_written_line_count == 8


def test_a_merge_that_gathers_others_is_no_change_of_its_own(robot: DatedRepository):
    """
    The batch branch holds the merge of the pull request it gathers.
    """
    robot.start_branch(branch_name="batch")
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN)
    robot.check_out(branch_name="batch")
    robot.merge_pull_request(number=3, branch_name="grip", day=WRITTEN)
    robot.return_to_default_branch()
    robot.merge_pull_request(number=4, branch_name="batch", day=MERGED)

    assert [
        change.pull_request_number for change in merged_changes(repository=robot)
    ] == [3]


def test_a_change_merged_twice_counts_once(robot: DatedRepository):
    """
    A batch landed the branch, and the merge that names it came in later.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN)
    robot.return_to_default_branch()
    robot.start_branch(branch_name="batch")
    robot.merge(branch_name="grip", subject="Merge #3: The grip", day=WRITTEN)
    robot.return_to_default_branch()
    robot.merge_pull_request(number=3, branch_name="grip", day=MERGED)
    robot.merge(branch_name="batch", subject="Merge the batch", day=MERGED)

    assert [
        (change.pull_request_number, change.branch_name)
        for change in merged_changes(repository=robot)
    ] == [(3, "grip")]


@pytest.mark.parametrize(
    ("branch_owner_names", "expected_numbers"),
    [(None, [3]), (frozenset({"someone"}), [3]), (frozenset({"else"}), [])],
    ids=["everyone", "the-owner", "another"],
)
def test_only_the_owners_branches_count(
    robot: DatedRepository, branch_owner_names, expected_numbers
):
    """
    The branch belongs to the account named someone.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN)
    robot.merge_pull_request(number=3, branch_name="grip", day=MERGED)

    changes = merged_changes(repository=robot, branch_owner_names=branch_owner_names)

    assert [change.pull_request_number for change in changes] == expected_numbers


@pytest.mark.parametrize(
    ("opener_by_number", "expected"),
    [
        ({}, MergeCredit.SESSION_COMMITS),
        ({3: GitHubAccount(login="colleague")}, MergeCredit.SOMEBODY_ELSE),
        ({3: GitHubAccount(login="Someone")}, MergeCredit.SESSION_COMMITS),
    ],
    ids=["not listed", "a colleague", "the owner"],
)
def test_a_merge_of_an_assistants_commits_is_theirs_who_opened_it(
    robot: DatedRepository,
    opener_by_number: dict[int, GitHubAccount],
    expected: MergeCredit,
):
    """
    The owner of its branch, who is the owner here, stands in where no list says.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN, author_name="Helper")
    robot.merge_pull_request(number=3, branch_name="grip", day=MERGED)

    (change,) = merged_changes(
        repository=robot,
        owner=OwnerIdentity(accounts=("someone",), session_names=("helper",)),
        opener_by_number=opener_by_number,
    )

    assert change.merge_credit is expected


@pytest.mark.parametrize(
    ("owner", "expected"),
    [
        pytest.param(
            OwnerIdentity(commit_names=("the second hand",)),
            MergeCredit.OWN_COMMIT,
            id="by-name",
        ),
        pytest.param(
            OwnerIdentity(commit_emails=("Second@example.com",)),
            MergeCredit.OWN_COMMIT,
            id="by-address",
        ),
        pytest.param(
            OwnerIdentity(commit_names=("Merger",)),
            MergeCredit.SOMEBODY_ELSE,
            id="another",
        ),
        pytest.param(OwnerIdentity(), MergeCredit.SOMEBODY_ELSE, id="nobody-known"),
    ],
)
def test_one_commit_of_the_owner_makes_a_merge_theirs(
    robot: DatedRepository, owner: OwnerIdentity, expected: MergeCredit
):
    """
    Two people wrote the branch, a third one merged it, and nobody minds letter case.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN, author_name="First Hand")
    robot.commit(
        subject="Mend the grip",
        day=WRITTEN,
        author_name="The Second Hand",
        author_email="second@example.com",
    )
    robot.merge_pull_request(
        number=3, branch_name="grip", day=MERGED, merger_name="Merger"
    )

    (change,) = merged_changes(repository=robot, owner=owner)

    assert change.merge_credit is expected


@pytest.mark.parametrize(
    ("merger_name", "expected"), [("Someone", True), ("Reviewer", False)]
)
def test_who_merged_it_says_whether_it_needed_another(
    robot: DatedRepository, merger_name, expected
):
    """
    The branch's only commit is by the person named Someone.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN, author_name="Someone")
    robot.merge_pull_request(
        number=3, branch_name="grip", day=MERGED, merger_name=merger_name
    )

    (change,) = merged_changes(repository=robot)

    assert change.is_merged_by_author is expected


def test_the_owner_merging_what_an_assistant_wrote_for_them_needed_nobody_else(
    robot: DatedRepository,
):
    """
    The person who merged it wrote none of its commits.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(subject="Write the grip", day=WRITTEN, author_name="Helper")
    robot.merge_pull_request(
        number=3, branch_name="grip", day=MERGED, merger_name="Owner"
    )

    (change,) = merged_changes(
        repository=robot,
        owner=OwnerIdentity(commit_names=("Owner",), session_names=("Helper",)),
    )

    assert change.is_merged_by_author


@pytest.mark.parametrize(
    ("tool_line_count", "expected"), [(9, WorkGroup.TOOLS), (3, WorkGroup.RESEARCH)]
)
def test_a_change_is_for_what_most_of_its_lines_are_for(
    robot: DatedRepository, tool_line_count, expected
):
    """
    Five of its lines are outside the folder of the tools.
    """
    robot.start_branch(branch_name="grip")
    robot.commit(
        subject="Write the grip",
        day=WRITTEN,
        files={
            Path("grip.py"): lines(prefix="grip", count=5),
            Path(".tools/deep/run.py"): lines(prefix="run", count=tool_line_count),
        },
    )
    robot.merge_pull_request(number=3, branch_name="grip", day=MERGED)

    (change,) = merged_changes(repository=robot, tool_path_patterns=(".tools/**",))

    assert change.group is expected
