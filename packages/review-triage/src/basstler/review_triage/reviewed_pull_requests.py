"""
The open pull requests on a repository that an account reviews, and marking their
mechanical files viewed for it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubReader, GitHubWriter
from basstler.github.exceptions import GraphQLErrorsReturned
from basstler.github.repository import (
    HasRepository,
    PullRequestReference,
    ReviewerInvolvement,
)
from basstler.json_model import ValidatedJSONModel
from basstler.review_triage.outputs import ViewedMarking
from basstler.review_triage.triage import TriageOutcome
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which names each pull request marked.
"""

# %% the search's answer


class SearchedPullRequest(ValidatedJSONModel):
    """
    One pull request the issue search found.
    """

    number: int
    """
    Its number on the repository it is opened on.
    """


class PullRequestSearchPage(ValidatedJSONModel):
    """
    One page of the issue search's answer.
    """

    items: tuple[SearchedPullRequest, ...]
    """
    The pull requests found on this page.
    """


# %% the pull requests


@dataclass(frozen=True, kw_only=True)
class ReviewedPullRequests(HasRepository):
    """
    The repository's open pull requests that ask the credential's account for a review
    or that it reviewed.
    """

    def references(self, *, github: GitHubReader) -> tuple[PullRequestReference, ...]:
        """
        :param github: Searches the repository's pull requests.
        :return: The pull requests, each once, the lowest number first.
        """
        numbers = {
            pull_request.number
            for involvement in ReviewerInvolvement
            for page in github.get_pages(
                path=self.repository.reviewer_pull_request_search_path(
                    involvement=involvement
                )
            )
            for pull_request in PullRequestSearchPage.from_json(data=page).items
        }
        return tuple(
            PullRequestReference(repository=self.repository, number=number)
            for number in sorted(numbers)
        )


# %% marking them


@dataclass(frozen=True, kw_only=True)
class ReviewsMarking(HasRepository):
    """
    Marks the mechanical files of several of the repository's pull requests viewed, each
    recorded in the pull request's own checkpoints.
    """

    github: GitHubWriter
    """
    The writer the requests are sent through.
    """

    git: GitCommandRunner
    """
    The clone keeping the checkpoints.
    """

    def mark(self, *, outcomes: Iterable[TriageOutcome]) -> None:
        """
        Mark one pull request after the other, going on past a refused one.

        :param outcomes: The pull requests, triaged.
        :raises GraphQLErrorsReturned: Once every one was tried, if any was refused.
        """
        refusals: list[str] = []
        for outcome in outcomes:
            reference = PullRequestReference(
                repository=self.repository, number=outcome.pull_request.number
            )
            refused = ViewedMarking(
                github=self.github,
                checkpoints=ViewedCheckpoints.from_clone(
                    git=self.git, pull_request=reference
                ),
            ).refusals(outcome=outcome)
            if refused:
                refusals.extend(f"{reference.url}: {refusal}" for refusal in refused)
                continue
            logger.info(
                f"Marked {len(outcome.files_to_mark_viewed)} mechanical files of "
                f"{reference.url} viewed"
            )
        if refusals:
            raise GraphQLErrorsReturned(messages=tuple(refusals))
