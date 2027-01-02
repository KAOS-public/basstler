"""
Tests for :mod:`basstler.plan_site.site_builds`: whether the plan site is still built.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
import yaml

from basstler.environment import GitHubCredentialVariable
from basstler.github.repository import Repository
from basstler.github.run_listing import RunListing
from basstler.github.workflows import TriggerEvent
from basstler.plan_site.dispatch_check import ReadRefusal
from basstler.plan_site.site_builds import (
    SiteBuildFailed,
    SiteBuildResultPending,
    SiteBuilds,
    SiteBuildsStopped,
    SiteBuildsUnreadable,
    SiteBuiltLately,
    SiteNeverBuilt,
    SiteNotKnownToBuildDaily,
    SiteWorkflowMissing,
)
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import (
    DailyBuildWorkflow,
    PlanSiteJob,
    SiteWorkflow,
    WorkflowFile,
)
from basstler.setup.report import CheckStatus
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.upstream_reviews.replay import ReplayingRestClient


@pytest.fixture
def site() -> SiteRepository:
    """
    The repository the plan site is built in.
    """
    return SiteRepository(repository=Repository.parse(text="an-owner/plans"))


def build_runs_path(site: SiteRepository) -> str:
    """
    :return: The path listing the runs of the site workflow alone.
    """
    return RunListing.workflow_path(
        repository=site.repository, workflow=SiteWorkflow.location
    )


def scheduled_starts_path(site: SiteRepository) -> str:
    """
    :return: The path listing the latest run the daily workflow's schedule started.
    """
    return RunListing.latest_scheduled_run_path(
        repository=site.repository, workflow=DailyBuildWorkflow.location
    )


def builds_of(
    listing: DatasetLocation,
    site: SiteRepository,
    *,
    since_latest_run: timedelta = timedelta(hours=1),
    scheduled_starts: DatasetLocation | None = None,
) -> SiteBuilds:
    """
    :param listing: The recorded run listing of the site repository.
    :param since_latest_run: How long after its latest run the listing is read.
    :param scheduled_starts: The recorded runs its schedule started, ``None`` where the
        repository has no daily workflow.
    :return: The site's builds, read from that listing.
    """
    answer = json.loads(TextFile(path=listing).read())
    latest = datetime.fromisoformat(answer["workflow_runs"][0]["created_at"])
    answers = {build_runs_path(site): answer}
    if scheduled_starts is not None:
        answers[scheduled_starts_path(site)] = json.loads(
            TextFile(path=scheduled_starts).read()
        )
    return SiteBuilds.read(
        client=PathAnsweringClient(answers=answers),
        site=site,
        checked_at=latest + since_latest_run,
    )


def test_a_recent_successful_build_is_as_it_should_be(site: SiteRepository):
    """
    A build that succeeded lately needs nothing.
    """
    builds = builds_of(DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED, site)

    assert isinstance(builds.state, SiteBuiltLately)
    assert builds.result().status is CheckStatus.OK


def test_a_site_not_built_for_days_is_reported(site: SiteRepository):
    """
    A site built daily that has had no success for days is not being updated.
    """
    builds = builds_of(
        DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        site,
        since_latest_run=timedelta(days=4),
        scheduled_starts=DatasetLocation.PLAN_SITE_DAILY_RUNS,
    )

    assert isinstance(builds.state, SiteBuildsStopped)
    assert builds.result().status is CheckStatus.NEEDS_SETUP
    assert f"{site.repository.url}/actions" in builds.result().detail


def test_a_stopped_daily_build_names_the_page_turning_it_on_again(
    site: SiteRepository,
):
    """
    GitHub turns a schedule off after 60 days without activity; its page turns it on.
    """
    builds = builds_of(
        DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        site,
        since_latest_run=timedelta(days=4),
        scheduled_starts=DatasetLocation.PLAN_SITE_DAILY_RUNS,
    )

    page = site.repository.workflow_page_url(workflow=DailyBuildWorkflow.location)
    assert page in builds.result().detail


def test_a_quiet_site_built_only_on_a_push_is_not_called_stopped(
    site: SiteRepository,
):
    """
    Without a daily workflow, days without a build may only be days without a push.
    """
    builds = builds_of(
        DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        site,
        since_latest_run=timedelta(days=4),
    )

    assert builds.is_overdue
    assert isinstance(builds.state, SiteNotKnownToBuildDaily)
    assert builds.result().status is CheckStatus.INFORMATIONAL


@pytest.mark.parametrize(
    "scheduled_starts",
    [DatasetLocation.PLAN_SITE_DAILY_RUNS, DatasetLocation.PLAN_SITE_DAILY_RUN_FAILED],
)
def test_a_stopped_daily_build_links_the_latest_run_of_the_daily_workflow(
    site: SiteRepository, scheduled_starts: DatasetLocation
):
    """
    The daily workflow may itself fail to start the build, which only its run shows.
    """
    builds = builds_of(
        DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED,
        site,
        since_latest_run=timedelta(days=4),
        scheduled_starts=scheduled_starts,
    )

    recorded = RunListing.from_json(
        data=json.loads(TextFile(path=scheduled_starts).read())
    ).workflow_runs[0]
    assert f"is {recorded.outcome} ({recorded.web_url})" in builds.result().detail


def test_a_refused_read_of_the_schedule_is_named(site: SiteRepository):
    """
    GitHub refusing to say whether a site is built daily is not the absence of a daily
    build.
    """
    answer = json.loads(TextFile(path=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED).read())
    latest = datetime.fromisoformat(answer["workflow_runs"][0]["created_at"])
    client = PathAnsweringClient(
        answers={build_runs_path(site): answer},
        forbidden={scheduled_starts_path(site)},
    )

    result = SiteBuilds.read(
        client=client, site=site, checked_at=latest + timedelta(days=4)
    ).result()

    failure = client.attempt_get(path=scheduled_starts_path(site)).failure
    assert result.status is CheckStatus.INFORMATIONAL
    assert ReadRefusal(failure=failure).describe() in result.detail


def test_a_site_built_lately_takes_one_read(site: SiteRepository):
    """
    Every session start reads the builds, so the schedule is read only where it decides.
    """
    answer = json.loads(TextFile(path=DatasetLocation.PLAN_SITE_RUNS_SUCCEEDED).read())
    client = ReplayingRestClient(responses={build_runs_path(site): answer})

    SiteBuilds.read(
        client=client,
        site=site,
        checked_at=datetime.fromisoformat(answer["workflow_runs"][0]["created_at"]),
    )

    assert client.calls == [build_runs_path(site)]


def test_a_failed_latest_build_is_reported(site: SiteRepository):
    """
    A failed latest build is named, however recent the success before it.
    """
    builds = builds_of(DatasetLocation.PLAN_SITE_RUNS_FAILED, site)

    assert isinstance(builds.state, SiteBuildFailed)
    assert builds.latest_run.web_url in builds.result().detail


def test_a_site_never_built_is_reported(site: SiteRepository):
    """
    A site repository without a build has published nothing.
    """
    builds = SiteBuilds.read(
        client=PathAnsweringClient(
            answers={build_runs_path(site): {"workflow_runs": []}}
        ),
        site=site,
    )

    assert isinstance(builds.state, SiteNeverBuilt)


def test_a_repository_without_the_site_workflow_says_so(site: SiteRepository):
    """
    A repository GitHub shows, but without the workflow, builds nothing until the site
    is published again.
    """
    builds = SiteBuilds.read(
        client=PathAnsweringClient(answers={site.repository.api_path: {}}), site=site
    )

    assert isinstance(builds.state, SiteWorkflowMissing)
    assert builds.result().status is CheckStatus.NEEDS_SETUP
    assert SiteWorkflow.location.name in builds.result().detail


def test_a_first_build_that_has_not_ended_is_not_verified(site: SiteRepository):
    """
    While the only build still runs, nothing tells whether the site is built.
    """
    answer = json.loads(TextFile(path=DatasetLocation.PLAN_SITE_RUNS_WAITING).read())
    unfinished = [run for run in answer["workflow_runs"] if run["conclusion"] is None]

    builds = SiteBuilds.read(
        client=PathAnsweringClient(
            answers={build_runs_path(site): {"workflow_runs": unfinished}}
        ),
        site=site,
    )

    assert len(builds.runs.workflow_runs) == len(unfinished) > 0
    assert isinstance(builds.state, SiteBuildResultPending)
    assert builds.result().status is CheckStatus.UNVERIFIED


def test_builds_the_session_cannot_read_are_not_called_broken(site: SiteRepository):
    """
    A refused listing says nothing of the site.
    """
    builds = SiteBuilds.read(client=PathAnsweringClient(), site=site)

    assert isinstance(builds.state, SiteBuildsUnreadable)
    assert builds.result().status is CheckStatus.INFORMATIONAL


# %% the workflow


def test_losing_the_schedule_does_not_lose_the_build_on_a_push(site: SiteRepository):
    """
    GitHub may turn a workflow with a schedule off, so the one a push starts has none.
    """
    workflow = SiteWorkflow(branch_or_tag="release", registry=site.repository)

    assert list(yaml.safe_load(workflow.text)[True]) == [TriggerEvent.WORKFLOW_DISPATCH]


def test_the_daily_workflow_starts_the_site_workflow_of_its_own_repository():
    """
    The repository's own token may start its workflows, so no secret is needed.
    """
    text = DailyBuildWorkflow().text

    (step,) = (
        WorkflowFile.from_yaml(workflow_text=text).jobs[PlanSiteJob.DISPATCH].steps
    )
    assert step.command == (
        f'gh workflow run {SiteWorkflow.location.name} --repo "$GITHUB_REPOSITORY"'
    )
    assert step.environment == {
        GitHubCredentialVariable.GH_TOKEN: "${{ github.token }}"
    }
    assert yaml.safe_load(text)["permissions"] == {"actions": "write"}


def test_the_site_is_also_built_daily():
    """
    The daily workflow runs on a schedule, so a release or a lost dispatch still reaches
    the site.
    """
    workflow = DailyBuildWorkflow()

    triggers = yaml.safe_load(workflow.text)[True]

    assert triggers["schedule"] == [{"cron": str(workflow.schedule)}]
