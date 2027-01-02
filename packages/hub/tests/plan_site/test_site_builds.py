"""
Tests for :mod:`basstler.plan_site.site_builds`: whether the plan site is still built.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
import yaml

from basstler.github.repository import Repository
from basstler.github.run_listing import RunListing
from basstler.plan_site.site_builds import (
    SiteBuildFailed,
    SiteBuildResultPending,
    SiteBuilds,
    SiteBuildsStopped,
    SiteBuildsUnreadable,
    SiteBuiltLately,
    SiteNeverBuilt,
)
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.workflows import SiteWorkflow
from basstler.setup.report import CheckStatus
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.github.path_answering_client import PathAnsweringClient


@pytest.fixture
def site() -> SiteRepository:
    """
    The repository the plan site is built in.
    """
    return SiteRepository(repository=Repository.parse(text="an-owner/plans"))


def builds_of(
    listing: DatasetLocation,
    site: SiteRepository,
    *,
    since_latest_run: timedelta = timedelta(hours=1),
) -> SiteBuilds:
    """
    :param listing: The recorded run listing of the site repository.
    :param since_latest_run: How long after its latest run the listing is read.
    :return: The site's builds, read from that listing.
    """
    answer = json.loads(TextFile(path=listing).read())
    latest = datetime.fromisoformat(answer["workflow_runs"][0]["created_at"])
    return SiteBuilds.read(
        client=PathAnsweringClient(
            answers={RunListing.every_branch_path(repository=site.repository): answer}
        ),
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
    )

    assert isinstance(builds.state, SiteBuildsStopped)
    assert builds.result().status is CheckStatus.NEEDS_SETUP
    assert f"{site.repository.url}/actions" in builds.result().detail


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
            answers={
                RunListing.every_branch_path(repository=site.repository): {
                    "workflow_runs": []
                }
            }
        ),
        site=site,
    )

    assert isinstance(builds.state, SiteNeverBuilt)


def test_a_first_build_that_has_not_ended_is_not_verified(site: SiteRepository):
    """
    While the only build still runs, nothing tells whether the site is built.
    """
    path = RunListing.every_branch_path(repository=site.repository)
    answer = json.loads(TextFile(path=DatasetLocation.PLAN_SITE_RUNS_WAITING).read())
    unfinished = [run for run in answer["workflow_runs"] if run["conclusion"] is None]

    builds = SiteBuilds.read(
        client=PathAnsweringClient(answers={path: {"workflow_runs": unfinished}}),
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


def test_the_site_is_also_built_daily(site: SiteRepository):
    """
    The site workflow builds on a schedule, so a release or a lost dispatch still
    reaches the site.
    """
    workflow = SiteWorkflow(branch_or_tag="release", registry=site.repository)

    triggers = yaml.safe_load(workflow.text)[True]

    assert triggers["schedule"] == [{"cron": str(workflow.schedule)}]
