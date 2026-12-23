"""
Pull request objects, paths and refusals shaped like GitHub's REST API's, for tests that
record its answers.
"""

from __future__ import annotations

import dataclasses
import json
from http import HTTPStatus
from typing import Any

from basstler.github.client import HttpMethod
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.pull_request_record import (
    PullRequestBaseBranch,
    PullRequestHead,
    RestPullRequestDetails,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import GitHubRepository, PullRequestListState
from basstler.github.states import RestPullRequestState
from basstler.github.web_url import HasWebUrl

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteSampleText

# %% pull request objects


def api_pull_request(reference: PullRequestReference, **details: Any) -> dict[str, Any]:
    """
    Build one pull request object shaped like the pulls API's.

    :param reference: The pull request to describe.
    :param details: The fields of :class:`RestPullRequestDetails` to replace.
    """
    described = RestPullRequestDetails(
        number=reference.number,
        state=RestPullRequestState.OPEN,
        draft=False,
        head=PullRequestHead(
            branch=f"branch-{reference.number}",
            commit=SiteSampleText.HEAD_COMMIT,
            repository=reference.repository,
        ),
        base=PullRequestBaseBranch(branch="main"),
        labels=[],
        title=f"A pull request #{reference.number}",
    )
    return {
        **dataclasses.replace(described, **details).to_json(),
        **HasWebUrl(web_url=reference.url).to_json(),
    }


# %% paths and answers


def listing_path(
    repository: Repository, state: PullRequestListState = PullRequestListState.ALL
) -> str:
    """
    :param repository: The repository whose pull requests are listed.
    :param state: Which of its pull requests are listed.
    :return: The path they are listed from.
    """
    return (
        f"/{repository.api_path}/pulls?state={state.state_parameter_value}"
        f"&per_page={GitHubRepository.page_size}"
    )


def details_of(repository: Repository) -> dict[str, Any]:
    """
    :param repository: A repository the source can read.
    :return: The recorded response to the read of its details.
    """
    return {
        f"/{repository.api_path}": json.loads(
            DatasetLocation.REPOSITORY_NOT_FORK.read_text(encoding="utf-8")
        )
    }


def pull_request_path(reference: PullRequestReference) -> str:
    """
    :param reference: The pull request to read.
    :return: The path it is read from on its own.
    """
    return f"/{reference.repository.pull_request_path(number=reference.number)}"


def refusal(repository: Repository, status: HTTPStatus) -> GitHubRequestFailed:
    """
    :param repository: The repository whose details are read.
    :param status: The status GitHub answers with.
    :return: The refused read of its details.
    """
    return GitHubRequestFailed.from_status(
        status=status,
        detail="",
        method=HttpMethod.GET,
        path=f"/{repository.api_path}",
        credential_origin=CredentialProvider.CALLER,
    )
