"""
Tests for :mod:`basstler.plan_site.ranking_origin_reader`: what a ranking says it could
not read.
"""

from __future__ import annotations

from enum import Enum
from http import HTTPStatus

from basstler.github.repository import Repository
from basstler.github.repository_visibility import RepositoryVisibility
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.structure import Plan
from basstler.plan_site.ranking_origin_reader import RankingOriginReader
from basstler.recommender.ranking_origin import UnreadWork
from basstler.recommender.task_source import RepositoryWork
from basstler.recommender.work_task import WaitingReason, WaitingWork

from basstler_testing.github.pull_request_api import refusal
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource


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


def reader_over(
    source: RecordedPullRequestSource, *waiting: WaitingWork
) -> RankingOriginReader:
    """
    :param source: What the build reads GitHub with.
    :param waiting: The work the ranking found waiting.
    :return: The reader over :attr:`ExampleRepository.RANKED`, whose plan names
        :attr:`ExampleRepository.NAMED_BY_ITS_PLAN`, where the site leaves nothing out.
    """
    item = manifest_item(
        "a",
        repository=str(ExampleRepository.NAMED_BY_ITS_PLAN.value),
        pull_request_number=7,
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


def test_a_build_that_read_everything_has_nothing_unread():
    """
    Whom it is for and who can read the repository stay unknown to this source.
    """
    origin = reader_over(RecordedPullRequestSource(records={})).read()

    [repository] = origin.repositories
    assert origin.unread == ()
    assert origin.account_id is None
    assert repository.visibility is RepositoryVisibility.UNREADABLE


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
            place=str(ExampleRepository.NAMED_BY_ITS_PLAN.value),
            reason=f"its pull requests: {failure.error_message()}",
        ),
    )


def test_issues_that_could_not_be_listed_are_unread():
    """
    With why the listing failed.
    """
    source = RecordedPullRequestSource(
        records={},
        issue_listing_failures={
            ExampleRepository.RANKED.value: "the rate limit is reached"
        },
    )

    assert reader_over(source).read().unread == (
        UnreadWork(
            place=str(ExampleRepository.RANKED.value),
            reason="its issues: the rate limit is reached",
        ),
    )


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
            place=str(ExampleRepository.RANKED.value),
            reason=f"{unread.title}: {WaitingReason.UPSTREAM_UNREAD}",
        ),
    )
