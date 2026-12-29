"""
Triaging a pull request from the commit it was last reviewed at, after it merged an
update of its base branch.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.github.pull_request_changes import CommitStart, MergeBaseStart
from basstler.review_triage.comparison import ChangeKinds, MechanicalChange
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome

from basstler_testing.github.reviewed_pull_request import ReviewedHistory

# %% the verdicts


@pytest.fixture
def triage_since_review(reviewed_history: ReviewedHistory) -> TriageOutcome:
    """
    :return: The sample pull request triaged since its reviewed commit.
    """
    return PullRequestTriager().triage(
        changes=reviewed_history.read(
            start=CommitStart(reference=reviewed_history.reviewed_commit.object_hash)
        )
    )


def mechanical_kinds(triage: TriageOutcome) -> dict[PurePosixPath, ChangeKinds]:
    """
    :param triage: A triaged pull request.
    :return: What the change of each of its mechanical files consists of, by path.
    """
    return {file.change.path: file.kinds for file in triage.mechanical_files}


def test_a_file_whose_own_change_a_merge_kept_is_mechanical(
    triage_since_review: TriageOutcome,
):
    """
    A file whose own change the merge left as it was is attributed to the merge.
    """
    assert mechanical_kinds(triage_since_review)[
        PurePosixPath("numbers.py")
    ] == frozenset({MechanicalChange.BASE_BRANCH_MERGE})


def test_a_file_the_base_branch_moved_is_attributed_to_the_merge(
    triage_since_review: TriageOutcome,
):
    """
    The base branch moved a file whose own change the pull request kept.
    """
    assert mechanical_kinds(triage_since_review)[
        PurePosixPath("text/words.py")
    ] == frozenset({MechanicalChange.BASE_BRANCH_MERGE})


def test_a_conflicted_file_whose_own_change_the_merge_kept_is_mechanical(
    triage_since_review: TriageOutcome,
):
    """
    Merging the reviewed commit with the base branch conflicts on the file, but the
    lines the pull request itself edits are the same as at the review.
    """
    assert mechanical_kinds(triage_since_review)[
        PurePosixPath("settings.py")
    ] == frozenset({MechanicalChange.BASE_BRANCH_MERGE})


def test_a_definition_moved_into_a_module_the_base_branch_added_is_mechanical(
    triage_since_review: TriageOutcome,
):
    """
    Since the review, the base branch added a module and the pull request moved a class
    into it, so only the move is the pull request's.
    """
    kinds = mechanical_kinds(triage_since_review)
    assert kinds[PurePosixPath("service/requests.py")] == frozenset(
        {MechanicalChange.DEFINITIONS_MOVED_IN}
    )
    assert kinds[PurePosixPath("service/errors.py")] == frozenset(
        {MechanicalChange.DEFINITIONS_MOVED_OUT}
    )


def test_a_file_the_pull_request_changed_since_the_review_needs_review(
    triage_since_review: TriageOutcome,
):
    """
    A file the pull request changed since the review needs review.
    """
    assert [file.change.path for file in triage_since_review.files_needing_review] == [
        PurePosixPath("greeting.py")
    ]


def test_the_whole_pull_request_is_triaged_from_its_merge_base(
    reviewed_history: ReviewedHistory,
):
    """
    Without a reviewed commit, no file is attributed to a merge.
    """
    triage = PullRequestTriager().triage(
        changes=reviewed_history.read(start=MergeBaseStart())
    )
    assert not any(
        MechanicalChange.BASE_BRANCH_MERGE in kinds
        for kinds in mechanical_kinds(triage).values()
    )
