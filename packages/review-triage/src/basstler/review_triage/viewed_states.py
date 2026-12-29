"""
Triaging each file of a pull request from where the viewer last viewed it, by the viewed
states GitHub lists and the heads files were seen viewed at.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from basstler.git.commit import GitCommit
from basstler.github.pull_request_changes import (
    CommitStart,
    ComparisonStart,
    FetchedPullRequest,
    LastReviewStart,
    PullRequestChanges,
    PullRequestChangesReader,
    StartCommit,
    StartReason,
)
from basstler.github.repository import PullRequestReference
from basstler.review_triage.comparison import FileVerdict
from basstler.review_triage.file_listing import (
    FileListing,
    FileListingReader,
    FileViewedState,
)
from basstler.review_triage.renames import RenameDecisions, RenameMap
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger.
"""

# %% where each file starts


@dataclass(frozen=True, kw_only=True)
class ViewedStateStart(ComparisonStart):
    """
    The merge base, from which :class:`ViewedFilesTriage` reads the whole change before
    starting each file where the viewer last viewed it.
    """

    def start_commit(self, *, fetched: FetchedPullRequest) -> StartCommit:
        return StartCommit(commit=fetched.merge_base, reason=StartReason.VIEWED_FILES)


@dataclass(frozen=True, kw_only=True)
class JudgedFiles:
    """
    The files of a pull request judged from one start.
    """

    changes: PullRequestChanges
    """
    The pull request's changes since that start.
    """

    paths: frozenset[PurePosixPath]
    """
    The files judged by them.
    """


# %% the triage


@dataclass(frozen=True, kw_only=True)
class ViewedFilesTriage:
    """
    Triages a pull request without the files the viewer viewed as they are, judging a
    file changed since from the head it was seen viewed at, and any other file from the
    merge base.
    """

    triager: PullRequestTriager
    """
    Judges the files from each start.
    """

    reader: PullRequestChangesReader
    """
    Reads the pull request.
    """

    pull_request: PullRequestReference
    """
    The pull request.
    """

    listing_reader: FileListingReader
    """
    Reads the files GitHub lists, with the viewer's state of each.
    """

    checkpoints: ViewedCheckpoints
    """
    The heads its files were seen viewed at.
    """

    def outcome(self) -> TriageOutcome:
        """
        :return: Its triage, from :class:`LastReviewStart` when GitHub refuses to list
            its files; the files seen viewed are recorded in :attr:`checkpoints`.
        :raises PullRequestHeadMoved: If GitHub lists them at another head commit.
        """
        fetched = self.reader.fetch(
            repository=self.pull_request.repository, number=self.pull_request.number
        )
        listed = self.listing_reader.read(pull_request=fetched.pull_request)
        if listed.refusals:
            logger.warning(
                "Triaging from your last review, as GitHub did not list the files "
                f"you viewed: {'; '.join(listed.refusals)}"
            )
            return self.triager.triage(
                changes=fetched.changes_since(start=LastReviewStart())
            )
        listing: FileListing = listed.result
        viewed = listing.paths_in_state(state=FileViewedState.VIEWED)
        self.checkpoints.record(
            viewer=listing.viewer, head_commit=fetched.head_commit, paths=viewed
        )
        whole = fetched.changes_since(start=ViewedStateStart())
        changed_paths = frozenset(change.path for change in whole.files)
        judged = self.judged_since_viewed(fetched=fetched, listing=listing)
        since_viewed = frozenset().union(*(files.paths for files in judged))
        from_merge_base = JudgedFiles(
            changes=whole, paths=changed_paths - viewed - since_viewed
        )
        return self.combined_outcome(
            whole=whole,
            judged=(*judged, from_merge_base),
            viewed_files=viewed & changed_paths,
        )

    def judged_since_viewed(
        self, *, fetched: FetchedPullRequest, listing: FileListing
    ) -> tuple[JudgedFiles, ...]:
        """
        :param fetched: The pull request.
        :param listing: The files GitHub lists, with the viewer's state of each.
        :return: The files changed since they were viewed, by the head commit each was
            seen viewed at, for each such commit the head still contains.
        """
        viewed_commits = self.checkpoints.viewed_commits(viewer=listing.viewer)
        paths_by_commit: dict[GitCommit, set[PurePosixPath]] = {}
        for path in listing.paths_in_state(state=FileViewedState.DISMISSED):
            if path in viewed_commits:
                paths_by_commit.setdefault(viewed_commits[path], set()).add(path)
        judged: list[JudgedFiles] = []
        for commit, paths in paths_by_commit.items():
            if not fetched.git.contains(
                candidate=commit.object_hash, descendant=fetched.head_commit.object_hash
            ):
                continue
            changes = fetched.changes_since(
                start=CommitStart(reference=commit.object_hash)
            )
            changed = paths & {change.path for change in changes.files}
            judged.append(JudgedFiles(changes=changes, paths=frozenset(changed)))
        return tuple(judged)

    def combined_outcome(
        self,
        *,
        whole: PullRequestChanges,
        judged: tuple[JudgedFiles, ...],
        viewed_files: frozenset[PurePosixPath],
    ) -> TriageOutcome:
        """
        :param whole: The pull request's whole change.
        :param judged: The files judged from each start, a later one's renames
            outranking an earlier one's in the report.
        :param viewed_files: The files left out.
        :return: The verdicts from every start as one triage, its samples picked from
            all of them together.
        """
        triager = replace(self.triager, sampling=None)
        outcomes = [
            triager.triage(changes=files.changes, judged_paths=files.paths)
            for files in judged
            if files.paths
        ]
        verdicts: dict[PurePosixPath, FileVerdict] = {
            verdict.change.path: verdict
            for outcome in outcomes
            for verdict in outcome.files
        }
        renames = RenameMap.from_decisions(
            decisions=[
                RenameDecisions(accepted=outcome.renames.renames)
                for outcome in outcomes
            ]
        )
        files = tuple(
            verdicts[change.path] for change in whole.files if change.path in verdicts
        )
        return TriageOutcome(
            pull_request=whole.pull_request,
            renames=renames,
            files=files,
            start=whole.start,
            samples=self.triager.samples(renames=renames, files=files),
            viewed_files=viewed_files,
        )
