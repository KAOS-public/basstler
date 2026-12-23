"""
Triaging a pull request from the commit it was last reviewed at, after it merged an
update of its base branch.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

import pytest

from basstler.github.pull_request_changes import (
    CommitStart,
    ComparisonStart,
    LastCommitsStart,
    LastReviewStart,
    MergeBaseStart,
    PullRequestChanges,
    PullRequestChangesReader,
    StartCommit,
    StartReason,
)
from basstler.git.commit import GitCommit
from basstler.github.rest_models import RestReview
from basstler.github.review_models import Author
from basstler.review_triage.comparison import ChangeKinds, MechanicalChange
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import SAMPLE_REPOSITORY, ReviewedPullRequestReader
from .samples import BaseBranchMergeSample, DescriptionSample, PullRequestSample

# %% the history


@dataclass(frozen=True, kw_only=True)
class ReviewedHistory:
    """
    A pull request's history in a scratch repository: reviewed, then merging its base
    branch, then changed again.
    """

    repository: ScratchRepository
    """
    The repository holding the history.
    """

    base_branch_commit: GitCommit
    """
    The base branch's commit after its update.
    """

    reviewed_commit: GitCommit
    """
    The pull request's head commit when it was reviewed.
    """

    head_commit: GitCommit
    """
    The pull request's head commit now.
    """

    @property
    def reviews(self) -> tuple[RestReview, ...]:
        """
        The sample's reviews, each naming the commit of this history it was submitted
        against.
        """
        commits = {
            "base_branch_commit": self.base_branch_commit.object_hash,
            "reviewed_commit": self.reviewed_commit.object_hash,
            "head_commit": self.head_commit.object_hash,
        }
        return tuple(
            RestReview.from_json(
                data={**review, "commit_id": commits[review["commit_id"]]}
            )
            for review in BaseBranchMergeSample.REVIEWS.payload()
        )

    def read(
        self,
        *,
        start: ComparisonStart,
        reviews: tuple[RestReview, ...] = (),
        account_refused: bool = False,
    ) -> PullRequestChanges:
        """
        :param start: Where the changes are read from.
        :param reviews: The pull request's reviews.
        :param account_refused: Whether GitHub refuses to name the credential's account.
        :return: The pull request's changes.
        """
        payload = PullRequestSample.PAYLOAD.payload()
        payload["base"]["sha"] = self.base_branch_commit.object_hash
        payload["head"]["sha"] = self.head_commit.object_hash
        payload["body"] = DescriptionSample.WITHOUT_DECLARATION.read()
        reader = ReviewedPullRequestReader(
            payload=payload,
            account=None
            if account_refused
            else Author.from_json(
                data=BaseBranchMergeSample.AUTHENTICATED_USER.payload()
            ),
            reviews=reviews,
        )
        return PullRequestChangesReader(git=self.repository.git, github=reader).read(
            repository=SAMPLE_REPOSITORY, number=payload["number"], start=start
        )


def commit_tree(
    scratch_repository: ScratchRepository, tree: BaseBranchMergeSample
) -> GitCommit:
    """
    :param scratch_repository: The repository to commit in.
    :param tree: The files the commit holds, in place of the checkout's.
    :return: The commit holding them.
    """
    scratch_repository.run_git("rm", "-r", "--quiet", "--ignore-unmatch", ".")
    for path, text in tree.files().items():
        scratch_repository.write(relative_path=path, content=text)
    scratch_repository.commit_everything(message=tree)
    return GitCommit(object_hash=scratch_repository.git.commit_at(reference="HEAD"))


@pytest.fixture
def reviewed_history(scratch_repository: ScratchRepository) -> ReviewedHistory:
    """
    :return: The sample history, committed.
    """
    start = commit_tree(scratch_repository, BaseBranchMergeSample.BASE_TREE)
    scratch_repository.run_git("checkout", "--quiet", "-b", "feature")
    reviewed = commit_tree(scratch_repository, BaseBranchMergeSample.REVIEWED_TREE)
    scratch_repository.run_git("checkout", "--quiet", start.object_hash)
    update = commit_tree(scratch_repository, BaseBranchMergeSample.BASE_BRANCH_UPDATE)
    scratch_repository.run_git("checkout", "--quiet", "feature")
    scratch_repository.run_git(
        "merge", "--quiet", "--no-edit", "--strategy-option=theirs", update.object_hash
    )
    head = commit_tree(scratch_repository, BaseBranchMergeSample.HEAD_TREE)
    return ReviewedHistory(
        repository=scratch_repository,
        base_branch_commit=update,
        reviewed_commit=reviewed,
        head_commit=head,
    )


# %% the range


def test_the_changes_start_at_the_commit_given(reviewed_history: ReviewedHistory):
    """
    The changes start at the commit given.
    """
    changes = reviewed_history.read(
        start=CommitStart(reference=reviewed_history.reviewed_commit.object_hash)
    )
    assert changes.commits.base_commit == reviewed_history.reviewed_commit


def test_the_changes_start_at_the_viewers_last_submitted_review(
    reviewed_history: ReviewedHistory,
):
    """
    Another account's later review and the viewer's pending review are passed over.
    """
    changes = reviewed_history.read(
        start=LastReviewStart(), reviews=reviewed_history.reviews
    )
    assert changes.start == StartCommit(
        commit=reviewed_history.reviewed_commit, reason=StartReason.LAST_REVIEW
    )


def test_without_a_review_of_the_viewer_the_changes_start_at_the_merge_base(
    reviewed_history: ReviewedHistory,
):
    """
    Without a review of the viewer the changes start at the merge base.
    """
    changes = reviewed_history.read(start=LastReviewStart())
    assert changes.start == StartCommit(
        commit=GitCommit(
            object_hash=reviewed_history.repository.git.merge_base(
                first=reviewed_history.base_branch_commit.object_hash,
                second=reviewed_history.head_commit.object_hash,
            )
        ),
        reason=StartReason.MERGE_BASE,
    )


def test_a_credential_github_names_no_account_for_starts_at_the_merge_base(
    reviewed_history: ReviewedHistory,
):
    """
    An Actions token has submitted no review, so the whole change is read.
    """
    changes = reviewed_history.read(
        start=LastReviewStart(), reviews=reviewed_history.reviews, account_refused=True
    )
    assert changes.start.reason == StartReason.MERGE_BASE


def test_the_last_commits_count_a_merge_as_one(reviewed_history: ReviewedHistory):
    """
    The head commit and the merge before it are the last two commits, so the changes
    start at the reviewed commit, not at a commit of the base branch.
    """
    changes = reviewed_history.read(start=LastCommitsStart(count=2))
    assert changes.commits.base_commit == reviewed_history.reviewed_commit


def test_only_files_the_pull_request_changes_are_read_since_a_commit(
    reviewed_history: ReviewedHistory,
):
    """
    A file only the base branch changed is not part of the pull request, so GitHub could
    not mark it viewed.
    """
    changes = reviewed_history.read(
        start=CommitStart(reference=reviewed_history.reviewed_commit.object_hash)
    )
    assert [file.path for file in changes.files] == [
        PurePosixPath("greeting.py"),
        PurePosixPath("numbers.py"),
        PurePosixPath("service/errors.py"),
        PurePosixPath("service/requests.py"),
        PurePosixPath("settings.py"),
        PurePosixPath("text/words.py"),
    ]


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
