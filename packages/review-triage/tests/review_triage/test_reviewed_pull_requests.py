"""
Finding the open pull requests a reviewer takes part in, and marking their mechanical
files viewed.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubReader, GitHubWriter
from basstler.github.exceptions import GraphQLErrorsReturned
from basstler.github.repository import PullRequestReference, ReviewerInvolvement
from basstler.review_triage.reviewed_pull_requests import (
    ReviewedPullRequests,
    ReviewsMarking,
)
from basstler.review_triage.triage import TriageOutcome
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.text_file import TextFile

from basstler_testing.scratch_repository import ScratchRepository

from .conftest import SAMPLE_REPOSITORY, RefusingWriter, listing_of
from .samples import ReviewTriageDataset

# %% a search answering each involvement with its own page


@dataclass(frozen=True, kw_only=True)
class SearchByInvolvement(GitHubReader):
    """
    Answers the search for each involvement on the sample repository with its page.
    """

    pages: dict[ReviewerInvolvement, Path] = field(
        default_factory=lambda: {
            ReviewerInvolvement.REVIEW_REQUESTED: (
                ReviewTriageDataset.REVIEW_REQUESTED_PULL_REQUESTS
            ),
            ReviewerInvolvement.REVIEWED: ReviewTriageDataset.REVIEWED_PULL_REQUESTS,
        }
    )
    """
    The file holding the page each involvement is answered with.
    """

    def get(self, *, path: str) -> Any:
        raise AssertionError(f"read only as a listing: {path}")

    def get_pages(self, *, path: str) -> list[Any]:
        (page,) = [
            page
            for involvement, page in self.pages.items()
            if path
            == SAMPLE_REPOSITORY.reviewer_pull_request_search_path(
                involvement=involvement
            )
        ]
        return [json.loads(TextFile(path=page).read())]


# %% the pull requests found


def test_every_pull_request_requested_or_reviewed_is_found_once_lowest_first():
    """
    A pull request both asking the account for a review and reviewed by it is found
    once.
    """
    found = ReviewedPullRequests(repository=SAMPLE_REPOSITORY).references(
        github=SearchByInvolvement()
    )

    assert found == tuple(
        PullRequestReference(repository=SAMPLE_REPOSITORY, number=number)
        for number in (3, 7, 12)
    )


# %% marking them


def marking(
    writer: GitHubWriter, scratch_repository: ScratchRepository
) -> ReviewsMarking:
    """
    :param writer: Sends the markings.
    :param scratch_repository: The clone the checkpoints are kept in.
    :return: Marking the sample repository's pull requests with it.
    """
    return ReviewsMarking(
        repository=SAMPLE_REPOSITORY,
        github=writer,
        git=GitCommandRunner(working_directory=scratch_repository.project_root),
    )


def test_each_pull_request_s_files_are_marked_and_recorded_in_its_own_checkpoints(
    sample_triage: TriageOutcome, scratch_repository: ScratchRepository
):
    """
    The files marked are recorded as viewed at the head of the pull request marked.
    """
    writer = listing_of(sample_triage)
    marks = marking(writer, scratch_repository)

    marks.mark(outcomes=[sample_triage])

    paths = [file.change.path for file in sample_triage.files_to_mark_viewed]
    pull_request = sample_triage.pull_request
    checkpoints = ViewedCheckpoints.from_clone(
        git=marks.git,
        pull_request=PullRequestReference(
            repository=SAMPLE_REPOSITORY, number=pull_request.number
        ),
    )
    assert writer.marked_paths == paths
    assert checkpoints.viewed_commits(viewer=writer.viewer) == dict.fromkeys(
        paths, pull_request.tips.head.commit
    )


def test_a_refused_pull_request_is_raised_once_every_one_was_tried(
    sample_triage: TriageOutcome, scratch_repository: ScratchRepository
):
    """
    A refusal neither stops the other pull requests nor goes unreported.
    """
    tried: list[TriageOutcome] = []

    def outcomes() -> Iterator[TriageOutcome]:
        """
        :return: The sample twice, noting each once it is asked for.
        """
        for outcome in (sample_triage, sample_triage):
            tried.append(outcome)
            yield outcome

    marks = marking(RefusingWriter(status=HTTPStatus.FORBIDDEN), scratch_repository)
    with pytest.raises(GraphQLErrorsReturned) as raised:
        marks.mark(outcomes=outcomes())
    assert tried == [sample_triage, sample_triage]
    assert len(raised.value.messages) == len(tried)
