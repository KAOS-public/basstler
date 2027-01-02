"""
Tests for :mod:`basstler.plan_site.ranking_origin_reader`: what a ranking says it could
not read.
"""

from __future__ import annotations

import json
from enum import Enum
from http import HTTPStatus

import pytest

from basstler.github.pull_request_record import PullRequestField
from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    RepositoryListing,
)
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.github.states import CombinedCheckState
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.structure import Plan
from basstler.plan_site.ranking_origin_reader import RankingOriginReader
from basstler.recommender.ranking_origin import UnreadWork
from basstler.recommender.task_source import RepositoryWork
from basstler.recommender.work_task import (
    ReadyToMerge,
    WaitingReason,
    WaitingWork,
)
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation, RecordedRankedWorkAnswer
from basstler_testing.github.pull_request_api import (
    api_pull_request,
    details_of,
    listing_path,
    refusal,
)
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource


# %% the work ranked


class ExampleRepository(Enum):
    """
    The repositories the ranking under test reads.
    """

    RANKED = Repository(owner="example", name="widgets")
    """
    The repository whose plan is ranked.
    """

    NAMED_BY_ITS_PLAN = Repository(owner="example", name="parts")
    """
    Another repository, which the plan's one item has its pull request on.
    """


class ExamplePullRequest(Enum):
    """
    The pull requests the plan's items have.
    """

    OF_THE_ITEM = PullRequestReference(
        repository=ExampleRepository.NAMED_BY_ITS_PLAN.value, number=12
    )
    """
    The one of its only item.
    """


def reader_over(
    source: RecordedPullRequestSource, *waiting: WaitingWork
) -> RankingOriginReader:
    """
    :param source: What the build reads GitHub with.
    :param waiting: The work the ranking found waiting.
    :return: The reader over :attr:`ExampleRepository.RANKED`, whose plan names
        :attr:`ExampleRepository.NAMED_BY_ITS_PLAN`, where the site leaves nothing out.
    """
    pull_request = ExamplePullRequest.OF_THE_ITEM.value
    item = manifest_item(
        "a",
        repository=str(pull_request.repository),
        pull_request_number=pull_request.number,
    )
    plan = Plan.from_mapping(data=minimal_plan(items=[item]))
    return RankingOriginReader(
        pull_request_source=source,
        repositories=(
            RepositoryWork(
                repository=ExampleRepository.RANKED.value,
                plans=(DependencyResolver(plan=plan),),
            ),
        ),
        left_out=(),
        waiting=waiting,
    )


# %% a build that read everything


def test_a_build_that_read_everything_has_nothing_unread():
    """
    Whom it is for and who can read the repository stay unknown to this source.
    """
    origin = reader_over(RecordedPullRequestSource(records={})).read()

    [repository] = origin.repositories
    assert origin.unread == ()
    assert origin.account_id is None
    assert repository.visibility is RepositoryVisibility.UNREADABLE


# %% what was not read


def test_pull_requests_a_plan_names_that_were_refused_are_unread():
    """
    The repository is the one the item names, not the plan's own.
    """
    failure = refusal(ExampleRepository.NAMED_BY_ITS_PLAN.value, HTTPStatus.NOT_FOUND)
    source = RecordedPullRequestSource(
        records={}, read_failures={ExampleRepository.NAMED_BY_ITS_PLAN.value: failure}
    )

    assert reader_over(source).read().unread == (
        UnreadWork(
            repository=ExampleRepository.NAMED_BY_ITS_PLAN.value,
            plan_id=None,
            reason=f"its pull requests: {failure.error_message()}",
            listing=RepositoryListing.PULL_REQUESTS,
        ),
    )


@pytest.mark.parametrize(
    ("repository", "listing"),
    [
        (ExampleRepository.RANKED, RepositoryListing.ISSUES),
        (ExampleRepository.NAMED_BY_ITS_PLAN, RepositoryListing.REVIEW_THREADS),
    ],
)
def test_what_could_not_be_listed_is_unread(
    repository: ExampleRepository, listing: RepositoryListing
):
    """
    With why the listing failed.
    """
    source = RecordedPullRequestSource(
        records={},
        listing_failures={repository.value: {listing: "the rate limit is reached"}},
    )

    assert reader_over(source).read().unread == (
        UnreadWork(
            repository=repository.value,
            plan_id=None,
            reason=f"its {listing}: the rate limit is reached",
            listing=listing,
        ),
    )


@pytest.mark.parametrize(
    ("answer", "is_read"),
    [
        (RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_LAST_PAGE, True),
        (RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_REFUSED, False),
    ],
)
def test_a_pull_request_ready_to_merge_is_a_task_or_its_repository_is_unread(
    answer: RecordedRankedWorkAnswer, is_read: bool
):
    """
    While its review threads are not read, nobody is told to merge it.
    """
    pull_request = ExamplePullRequest.OF_THE_ITEM.value
    repository = pull_request.repository
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses=details_of(repository),
            pages={
                listing_path(repository): [
                    [
                        api_pull_request(
                            pull_request, {PullRequestField.REQUESTED_REVIEWERS: []}
                        )
                    ]
                ]
            },
            write_answers=[json.loads(TextFile(path=answer.value).read())],
        ),
        reads_check_states=False,
        reads_review_threads=True,
    )
    live = source.live_pull_requests_of(references=[pull_request])
    [record] = live.pull_requests_by_repository[repository].values()
    record.check_state = CombinedCheckState.SUCCESS
    record.merges_into_default_branch = True

    unread = reader_over(source).read().unread

    assert ReadyToMerge.is_due_on(record=record) is is_read
    assert [work.repository for work in unread] == ([] if is_read else [repository])


@pytest.mark.parametrize(
    ("details", "reason"),
    [
        (
            DatasetLocation.REPOSITORY_NOT_FORK,
            "its review threads: only the first 1 of #13 were read",
        ),
        (
            DatasetLocation.REPOSITORY_PRIVATE,
            "its review threads: a pull request has more than were read",
        ),
        (None, "its review threads: a pull request has more than were read"),
    ],
    ids=["public", "private", "of unknown visibility"],
)
def test_only_a_public_repository_s_unread_threads_are_numbered(
    details: DatasetLocation | None, reason: str, caplog: pytest.LogCaptureFixture
):
    """
    A published day list holds the origin as it is, and a build's log is public too.
    """
    repository = ExampleRepository.NAMED_BY_ITS_PLAN.value
    answer = RecordedRankedWorkAnswer.OPEN_PULL_REQUEST_THREADS_BEYOND_ONE_PAGE
    source = GitHubPullRequestSource(
        client=RecordedGitHubClient(
            responses={repository.api_path: json.loads(TextFile(path=details).read())}
            if details
            else {},
            write_answers=[json.loads(TextFile(path=answer.value).read())],
        ),
        reads_check_states=False,
        reads_review_threads=True,
    )
    source.list_review_states_of(repository=repository)

    origin = reader_over(source).read()

    assert reason in [work.reason for work in origin.unread]
    is_numbered = "#13" in f"{json.dumps(origin.to_json())} {caplog.text}"
    assert is_numbered is (details is DatasetLocation.REPOSITORY_NOT_FORK)


def test_a_pull_request_waiting_on_an_unread_upstream_is_unread():
    """
    One that waits for review was read, so only the other is named.
    """
    unread, _ = waiting = [
        WaitingWork(
            repository=ExampleRepository.RANKED.value,
            title=f"Work that waits: {reason}",
            page_url=ExampleRepository.RANKED.value.url,
            reason=reason,
        )
        for reason in (WaitingReason.UPSTREAM_UNREAD, WaitingReason.REVIEW)
    ]
    reader = reader_over(RecordedPullRequestSource(records={}), *waiting)

    assert reader.read().unread == (
        UnreadWork(
            repository=ExampleRepository.RANKED.value,
            plan_id=None,
            reason=f"{unread.title}: {WaitingReason.UPSTREAM_UNREAD}",
            listing=RepositoryListing.UPSTREAM_PULL_REQUESTS,
        ),
    )
