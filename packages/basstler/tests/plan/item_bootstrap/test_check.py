"""
Tests for checking an item's manifest entry against local git.
"""

from __future__ import annotations

import pytest

from basstler.plan.item_bootstrap.check import ItemCheckRequest
from basstler.plan.item_bootstrap.exceptions import (
    ItemInBracketsError,
    UnknownItemError,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
)

from basstler_testing.scratch_repository import ScratchRepository
from .bootstrap_scenario import (
    EXISTING_ITEM,
    NEW_BRANCH,
    NEW_ITEM,
    PLAN_IDENTIFIER,
    PLAN_MANIFEST,
    PULL_REQUEST_NUMBER,
    opened_item_fields,
    publish_new_branch,
    update_request,
)
from .conftest import repository_publishing

# %% checking what the manifest claims against local git


def check_existing_item(repository: ScratchRepository) -> object:
    """
    :param repository: The scratch repository to check within.
    :return: What checking the fixture's unstarted item reports.
    """
    return ItemCheckRequest(
        plan_identifier=PLAN_IDENTIFIER, item_identifier=EXISTING_ITEM
    ).check(project_root=repository.project_root)


def test_a_recorded_branch_that_was_never_published_is_reported_stale(
    bootstrap_repository: ScratchRepository,
):
    """
    A recorded branch that was never published is reported stale.
    """
    update_request(values_by_key={ManifestKey.BRANCH: NEW_BRANCH}).update(
        project_root=bootstrap_repository.project_root
    )

    report = check_existing_item(bootstrap_repository)

    assert [finding.manifest_key for finding in report.findings] == [ManifestKey.BRANCH]
    assert report.findings[0].recorded == NEW_BRANCH
    assert report.exit_code is PlanItemBootstrapExitCode.MANIFEST_IS_STALE


def test_an_item_recording_a_published_branch_reports_nothing_stale(
    bootstrap_repository: ScratchRepository,
):
    """
    An item recording a published branch reports nothing stale.
    """
    publish_new_branch(bootstrap_repository)
    update_request(values_by_key=opened_item_fields()).update(
        project_root=bootstrap_repository.project_root
    )

    report = check_existing_item(bootstrap_repository)

    assert report.findings == ()
    assert report.exit_code is PlanItemBootstrapExitCode.SUCCESS


def test_a_published_branch_with_no_session_recorded_is_reported_stale(
    bootstrap_repository: ScratchRepository,
):
    """
    A published branch with no session recorded is reported stale.
    """
    publish_new_branch(bootstrap_repository)
    update_request(
        values_by_key={
            ManifestKey.BRANCH: NEW_BRANCH,
            ManifestKey.STATUS: ItemStatus.IN_PROGRESS,
            ManifestKey.PULL_REQUEST_NUMBER: PULL_REQUEST_NUMBER,
        }
    ).update(project_root=bootstrap_repository.project_root)

    report = check_existing_item(bootstrap_repository)

    assert [finding.manifest_key for finding in report.findings] == [
        ManifestKey.SESSION
    ]


def test_a_branch_exists_while_the_item_is_still_not_started(
    bootstrap_repository: ScratchRepository,
):
    """
    A branch exists while the item is still not started.
    """
    publish_new_branch(bootstrap_repository)
    update_request(values_by_key={ManifestKey.BRANCH: NEW_BRANCH}).update(
        project_root=bootstrap_repository.project_root
    )

    report = check_existing_item(bootstrap_repository)

    status_finding = next(
        finding
        for finding in report.findings
        if finding.manifest_key is ManifestKey.STATUS
    )
    assert ItemStatus(status_finding.recorded) is ItemStatus.NOT_STARTED


def test_checking_an_unknown_item_is_refused(bootstrap_repository: ScratchRepository):
    """
    Checking an unknown item is refused.
    """
    with pytest.raises(UnknownItemError):
        ItemCheckRequest(
            plan_identifier=PLAN_IDENTIFIER, item_identifier=NEW_ITEM
        ).check(project_root=bootstrap_repository.project_root)


def test_checking_an_item_no_edit_reaches_into_is_refused(
    repository_with_an_item_in_braces: ScratchRepository,
):
    """
    Whoever pushes the item's branch themselves learns first that it cannot be recorded.
    """
    with pytest.raises(ItemInBracketsError):
        check_existing_item(repository_with_an_item_in_braces)


@pytest.mark.parametrize("is_branch_published", [True, False])
def test_a_status_no_plan_has_is_reported_stale(
    scratch_repository: ScratchRepository, is_branch_published: bool
):
    """
    A misspelt status is named, whatever became of the item's branch.
    """
    misspelt = "startd"
    manifest = ManifestText.from_text(manifest_text=PLAN_MANIFEST).set_item_fields(
        plan_identifier=PLAN_IDENTIFIER,
        item_identifier=EXISTING_ITEM,
        values_by_key={**opened_item_fields(), ManifestKey.STATUS: misspelt},
    )
    repository = repository_publishing(scratch_repository, manifest)
    if is_branch_published:
        publish_new_branch(repository)

    report = check_existing_item(repository)

    assert [
        finding.recorded
        for finding in report.findings
        if finding.manifest_key is ManifestKey.STATUS
    ] == [misspelt]
