"""
Reading the upstream's open pull requests through the fork's Action, for the board.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from basstler.github.repository_access import GitHubRepository
from basstler.upstream_reviews.action.open_pull_requests import (
    OpenPullRequestsAnswer,
    OpenPullRequestsRequest,
    UpstreamPullRequests,
)
from basstler.upstream_reviews.action.__main__ import ActionCommand, main
from basstler.upstream_reviews.action.branch import ActionFile, ActionInstallation
from basstler.upstream_reviews.action.read import ActionRead

from basstler_testing.github.pull_request_samples import (
    PullRequestHeadRepository,
    StackPullRequestNumber,
)
from basstler_testing.constants.stack import StackBranch
from basstler_testing.github.listed_repository import an_api_record
from basstler_testing.github.listed_repository import ListedRepository
from .test_action import (
    BRANCH_OR_TAG,
    REQUEST_IDENTIFIER,
    UPSTREAM,
    Fork,
    sent_long_ago,
)
from basstler.text_file import TextFile

# %% the request and its answer


def a_request() -> OpenPullRequestsRequest:
    """:return: A request for the upstream's pull requests from the board's fork."""
    return OpenPullRequestsRequest(
        request_identifier=REQUEST_IDENTIFIER,
        upstream=UPSTREAM,
        fork=PullRequestHeadRepository.FORK.value,
    )


def an_upstream() -> ListedRepository:
    """:return: An upstream with one pull request from the fork and one from another."""
    return ListedRepository(
        records=(
            an_api_record(
                number=StackPullRequestNumber.UPSTREAM, head=StackBranch.PARENT
            ),
            an_api_record(
                number=StackPullRequestNumber.CHILD,
                head=StackBranch.CHILD,
                head_repository=PullRequestHeadRepository.ANOTHER_CONTRIBUTORS_FORK.value,
            ),
        )
    )


def test_a_sent_request_reads_back_as_itself():
    """
    A sent request reads back as itself.
    """
    assert OpenPullRequestsRequest.from_json(data=a_request().to_json()) == a_request()


def test_a_request_of_another_kind_is_not_read_as_this_one():
    """
    A request naming another read is refused.
    """
    with pytest.raises(ValidationError):
        OpenPullRequestsRequest.from_json(
            data={**a_request().to_json(), "kind": "another-read"}
        )


def test_the_answer_holds_only_the_pull_requests_opened_from_the_fork():
    """
    The answer holds only the pull requests opened from the fork.
    """
    answer = OpenPullRequestsAnswer.answering(
        request=a_request(), upstream=an_upstream()
    )

    assert answer.upstream_pull_requests == UpstreamPullRequests(
        fork=PullRequestHeadRepository.FORK.value,
        pull_request_by_branch={StackBranch.PARENT: StackPullRequestNumber.UPSTREAM},
    )


def test_a_committed_answer_reads_back_as_itself():
    """
    A committed answer reads back as itself.
    """
    answer = OpenPullRequestsAnswer.answering(
        request=a_request(), upstream=an_upstream()
    )

    assert (
        OpenPullRequestsAnswer.from_json(data=json.loads(json.dumps(answer.to_json())))
        == answer
    )


# %% the run


def test_the_run_commits_its_answer_onto_the_request_s_branch(
    fork: Fork, tmp_path, monkeypatch
):
    """
    The run commits its answer onto the request s branch.
    """
    monkeypatch.setattr(
        GitHubRepository,
        "from_environment",
        classmethod(lambda cls, repository: an_upstream()),
    )
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    read = ActionRead(branch=fork.branch, request=a_request())
    read.send()
    request_file = tmp_path / ActionFile.REQUEST
    TextFile(path=request_file).write(text=json.dumps(a_request().to_json()))

    status = main(
        [
            "--project-root",
            str(fork.clone),
            ActionCommand.RUN,
            "--request",
            str(request_file),
        ]
    )

    assert status == 0
    assert read.collect() == OpenPullRequestsAnswer.answering(
        request=a_request(), upstream=an_upstream()
    )


def test_the_run_deletes_abandoned_requests_after_answering(
    fork: Fork, tmp_path, monkeypatch
):
    """
    The run deletes abandoned requests after answering.
    """
    monkeypatch.setattr(
        GitHubRepository,
        "from_environment",
        classmethod(lambda cls, repository: an_upstream()),
    )
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    abandoned = sent_long_ago(fork, monkeypatch)
    read = ActionRead(branch=fork.branch, request=a_request())
    read.send()
    request_file = tmp_path / ActionFile.REQUEST
    TextFile(path=request_file).write(text=json.dumps(a_request().to_json()))

    main(
        [
            "--project-root",
            str(fork.clone),
            ActionCommand.RUN,
            "--request",
            str(request_file),
        ]
    )

    assert abandoned.request_branch.name not in fork.branches()
    assert read.request_branch.name in fork.branches()


# %% the session's side


def test_the_answer_committed_for_the_request_is_collected(fork: Fork):
    """
    The answer committed for the request is collected.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    read = ActionRead(branch=fork.branch, request=a_request())
    read.send()
    answer = OpenPullRequestsAnswer.answering(
        request=a_request(), upstream=an_upstream()
    )
    fork.answer(result=answer)

    assert read.wait(timeout=0) == answer
