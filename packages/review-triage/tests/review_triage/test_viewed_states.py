"""
Triaging each file of a pull request from where the viewer last viewed it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from http import HTTPStatus
from pathlib import PurePosixPath

import pytest

from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.client import GitHubWriter
from basstler.github.pull_request_changes import (
    PullRequestChangesReader,
    StartCommit,
    StartReason,
)
from basstler.github.repository import PullRequestReference
from basstler.github.review_models import Author
from basstler.review_triage.comparison import FileNeedingReview, MechanicalFile
from basstler.review_triage.exceptions import PullRequestHeadMoved
from basstler.review_triage.file_listing import (
    FileListingReader,
    FileViewedState,
    RepeatableRequestSender,
)
from basstler.review_triage.outputs import MarkdownReport, ViewedMarking
from basstler.review_triage.review_samples import ReviewSampling
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.review_triage.viewed_request import MarkViewedRequest, ViewedMarkingRoutes
from basstler.review_triage.viewed_states import ViewedFilesTriage

from basstler_testing.github.reviewed_pull_request import ReviewedPullRequestReader
from basstler_testing.scratch_repository import ScratchRepository

from .conftest import (
    SAMPLE_REPOSITORY,
    FileListingWriter,
    RefusingWriter,
    WorkflowRepositoryClient,
)
from .samples import PullRequestSample, ViewedStateSample

# %% the sample


class SampleFile(Enum):
    """
    The sample's files, named for how the viewer viewed them.
    """

    NEVER_VIEWED = PurePosixPath("reformatted.py")
    """
    Never viewed, its imports reordered.
    """

    VIEWED = PurePosixPath("viewed.py")
    """
    Viewed at the head.
    """

    REVIEWED = PurePosixPath("reviewed.py")
    """
    Its value changed in the first commit, where it was viewed, and its imports were
    reordered since.
    """

    UNRECORDED = PurePosixPath("unrecorded.py")
    """
    Changed as :attr:`REVIEWED` was, but never viewed.
    """


@dataclass(frozen=True, kw_only=True)
class ViewedHistory:
    """
    The sample committed: its base, the commit the viewer viewed files at, and its head.
    """

    repository: ScratchRepository
    """
    The repository holding the commits.
    """

    base_commit: GitCommit
    """
    The commit the pull request started from.
    """

    viewed_commit: GitCommit
    """
    The pull request's first commit, which :attr:`SampleFile.REVIEWED` was viewed at.
    """

    head_commit: GitCommit
    """
    The pull request's head commit.
    """

    checkpoints: ViewedCheckpoints
    """
    Where the heads files were seen viewed at are kept.
    """

    viewer: Author = Author(login="reviewer")
    """
    The account the files are viewed by.
    """

    @property
    def pull_request(self) -> PullRequestReference:
        """
        The sample pull request.
        """
        return PullRequestReference(
            repository=SAMPLE_REPOSITORY,
            number=PullRequestSample.PAYLOAD.payload()["number"],
        )

    def triage(self, *, writer: GitHubWriter | None = None) -> TriageOutcome:
        """
        :param writer: What answers the file listing, :meth:`listing` when ``None``.
        :return: The sample triaged from where each file was last viewed.
        """
        payload = PullRequestSample.PAYLOAD.payload()
        payload["base"]["sha"] = self.base_commit.object_hash
        payload["head"]["sha"] = self.head_commit.object_hash
        return ViewedFilesTriage(
            triager=PullRequestTriager(sampling=ReviewSampling()),
            reader=PullRequestChangesReader(
                git=self.repository.git,
                github=ReviewedPullRequestReader(
                    payload=payload, account=None, reviews=()
                ),
            ),
            pull_request=self.pull_request,
            listing_reader=FileListingReader(
                request_sender=RepeatableRequestSender(github=writer or self.listing())
            ),
            checkpoints=self.checkpoints,
        ).outcome()

    def listing(self) -> FileListingWriter:
        """
        :return: A listing of every file of the sample at the head, as the viewer has
            viewed it.
        """
        return FileListingWriter(
            head_commit=self.head_commit,
            pages=(tuple(map(PurePosixPath, ViewedStateSample.HEAD_TREE.files())),),
            viewed_states={
                SampleFile.VIEWED.value: FileViewedState.VIEWED,
                SampleFile.REVIEWED.value: FileViewedState.DISMISSED,
            },
            viewer=self.viewer,
        )

    def record_reviewed_file(
        self, *, viewer: Author | None = None, commit: GitCommit | None = None
    ) -> None:
        """
        Record :attr:`SampleFile.REVIEWED` as viewed.

        :param viewer: Who viewed it, :attr:`viewer` when ``None``.
        :param commit: Where, :attr:`viewed_commit` when ``None``.
        """
        self.checkpoints.record(
            viewer=viewer or self.viewer,
            head_commit=commit or self.viewed_commit,
            paths=frozenset({SampleFile.REVIEWED.value}),
        )


@pytest.fixture
def viewed_history(scratch_repository: ScratchRepository) -> ViewedHistory:
    """
    :return: The sample committed, nothing recorded about where files were viewed.
    """
    commits: list[GitCommit] = []
    for tree in ViewedStateSample:
        for path, text in tree.files().items():
            scratch_repository.write(relative_path=path, content=text)
        scratch_repository.commit_everything(message=tree)
        commits.append(
            scratch_repository.git.commit_at(revision=UnresolvedRevision.head)
        )
    base_commit, viewed_commit, head_commit = commits
    return ViewedHistory(
        repository=scratch_repository,
        base_commit=base_commit,
        viewed_commit=viewed_commit,
        head_commit=head_commit,
        checkpoints=ViewedCheckpoints.from_clone(
            git=scratch_repository.git,
            pull_request=PullRequestReference(repository=SAMPLE_REPOSITORY, number=7),
        ),
    )


def verdict_types(outcome: TriageOutcome) -> dict[PurePosixPath, type]:
    """
    :param outcome: A triaged pull request.
    :return: The kind of verdict on each file judged, by its path.
    """
    return {file.change.path: type(file) for file in outcome.files}


# %% each file's start


def test_a_file_viewed_as_it_is_now_is_left_out(viewed_history: ViewedHistory):
    """
    The viewer has seen the file as it is, so it is counted but not judged.
    """
    outcome = viewed_history.triage()
    assert outcome.viewed_files == frozenset({SampleFile.VIEWED.value})
    assert SampleFile.VIEWED.value not in verdict_types(outcome)


def test_a_file_never_viewed_is_judged_from_the_merge_base(
    viewed_history: ViewedHistory,
):
    """
    Over the whole change one file's imports alone change and another's value does.
    """
    verdicts = verdict_types(viewed_history.triage())
    assert verdicts[SampleFile.NEVER_VIEWED.value] is MechanicalFile
    assert verdicts[SampleFile.UNRECORDED.value] is FileNeedingReview


def test_a_file_changed_since_it_was_viewed_is_judged_from_there(
    viewed_history: ViewedHistory,
):
    """
    Only the file's imports changed since the commit it was viewed at.
    """
    viewed_history.record_reviewed_file()
    assert (
        verdict_types(viewed_history.triage())[SampleFile.REVIEWED.value]
        is MechanicalFile
    )


def test_without_a_record_a_file_changed_since_it_was_viewed_is_judged_whole(
    viewed_history: ViewedHistory,
):
    """
    Nothing says which version the viewer saw, so its changed value needs review.
    """
    assert (
        verdict_types(viewed_history.triage())[SampleFile.REVIEWED.value]
        is FileNeedingReview
    )


def test_another_account_s_record_does_not_count(viewed_history: ViewedHistory):
    """
    What another account of the same clone viewed, this viewer has not seen.
    """
    viewed_history.record_reviewed_file(viewer=Author(login="somebody-else"))
    assert (
        verdict_types(viewed_history.triage())[SampleFile.REVIEWED.value]
        is FileNeedingReview
    )


def test_a_file_viewed_at_a_commit_the_head_does_not_contain_is_judged_whole(
    viewed_history: ViewedHistory,
):
    """
    A commit pushed over, as by a rebase, is no part of the head's history.
    """
    repository = viewed_history.repository
    repository.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.DETACH,
        viewed_history.viewed_commit.object_hash,
    )
    repository.run_git(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "pushed over",
    )
    viewed_history.record_reviewed_file(
        commit=repository.git.commit_at(revision=UnresolvedRevision.head)
    )
    assert (
        verdict_types(viewed_history.triage())[SampleFile.REVIEWED.value]
        is FileNeedingReview
    )


# %% what is recorded


def test_the_files_seen_viewed_are_recorded_at_the_head(viewed_history: ViewedHistory):
    """
    A viewed file is judged from this head once a later commit changes it.
    """
    viewed_history.triage()
    assert viewed_history.checkpoints.viewed_commits(viewer=viewed_history.viewer) == {
        SampleFile.VIEWED.value: viewed_history.head_commit
    }


def test_the_files_the_command_marks_are_recorded_at_the_head(
    viewed_history: ViewedHistory,
):
    """
    Files marked by the route ``mark-viewed`` takes are recorded beside the viewed one.
    """
    outcome = viewed_history.triage()
    ViewedMarkingRoutes(
        marking=ViewedMarking(
            github=viewed_history.listing(), checkpoints=viewed_history.checkpoints
        ),
        request=MarkViewedRequest(
            workflow_repository=SAMPLE_REPOSITORY,
            pull_request=viewed_history.pull_request,
        ),
        client=WorkflowRepositoryClient(),
    ).mark(outcome=outcome)
    assert viewed_history.checkpoints.viewed_commits(
        viewer=viewed_history.viewer
    ) == dict.fromkeys(
        [
            SampleFile.VIEWED.value,
            *(file.change.path for file in outcome.files_to_mark_viewed),
        ],
        viewed_history.head_commit,
    )


# %% the report


def test_the_report_counts_the_files_left_out(viewed_history: ViewedHistory):
    """
    The report says how many files it does not mention.
    """
    outcome = viewed_history.triage()
    assert (
        "Left out, as you viewed them as they are now: "
        f"{len(outcome.viewed_files)}." in MarkdownReport().render(outcome=outcome)
    )


# %% the listing


def test_without_the_listing_the_triage_starts_at_the_last_review(
    viewed_history: ViewedHistory,
):
    """
    Where GraphQL is refused, as in a cloud session, the last review is the start; an
    account GitHub names nobody for has none, so its triage starts at the merge base.
    """
    outcome = viewed_history.triage(writer=RefusingWriter(status=HTTPStatus.FORBIDDEN))
    assert outcome.start == StartCommit(
        commit=viewed_history.base_commit, reason=StartReason.MERGE_BASE
    )


def test_a_listing_at_another_head_is_refused(viewed_history: ViewedHistory):
    """
    The viewed states of another head say nothing of this one's files.
    """
    moved = replace(viewed_history.listing(), head_commit=viewed_history.viewed_commit)
    with pytest.raises(PullRequestHeadMoved):
        viewed_history.triage(writer=moved)
