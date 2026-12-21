"""
Tests for opening a plan's tracking issue and recording it on the notes branch.
"""

from __future__ import annotations

import json
import os

import pytest
import yaml

from basstler.git.branch import Branch
from basstler.github.issue import Issue
from basstler.personal_notes.branch import PersonalNotesLocation
from basstler.plan.exceptions import TrackingIssueAlreadyRecordedError
from basstler.plan.item_bootstrap.exceptions import PlanAddressUnavailableError
from basstler.plan.model import ManifestKey, PlanDocument, PlanManifest
from basstler.plan.tracking_issue import NewPlanTrackingIssue
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.locations import SiteProjectLocation
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteRepository, SiteSampleText
from basstler_testing.github.issue_opening_client import IssueOpeningClient
from basstler_testing.scratch_repository import ScratchRepository
from .bootstrap_scenario import PLAN_IDENTIFIER, PLAN_MANIFEST, published_plan

# %% opening the issue

PLAN_REPOSITORY = PlanManifest(content=yaml.safe_load(PLAN_MANIFEST)).default_repository
"""
The fixture plan's repository.
"""

PLAN_PAGE = SiteAddress(site_url=SiteSampleText.SITE_URL.value).plan_url(
    repository=SiteRepository.NOTES.value, plan_identifier=PLAN_IDENTIFIER
)
"""
The plan's page on the site the fixture's hub file names.
"""

TRACKING_ISSUE = NewPlanTrackingIssue.from_plan(
    repository=PLAN_REPOSITORY, plan_identifier=PLAN_IDENTIFIER, plan_address=PLAN_PAGE
)
"""
The tracking issue the fixture plan is to be given.
"""

OPENED_ISSUE = json.loads(
    TextFile(path=DatasetLocation.PLAN_TRACKING_OPENED_ISSUE).read()
)
"""
The issue GitHub answers the opening with.
"""


def opening_client() -> IssueOpeningClient:
    """
    :return: A client listing no open tracking issue and answering the opening with
        :data:`OPENED_ISSUE`.
    """
    return IssueOpeningClient(
        opened_issue=OPENED_ISSUE,
        pages={TRACKING_ISSUE.open_issues_path: [[]]},
    )


def test_opening_sends_the_issue_linking_the_plan_page(
    untracked_plan_repository: ScratchRepository,
):
    """
    The issue is opened once, on the plan's default repository, linking the page the hub
    file gives the plan.
    """
    client = opening_client()

    NewPlanTrackingIssue.open_and_record(
        plan_identifier=PLAN_IDENTIFIER,
        github=client,
        project_root=untracked_plan_repository.project_root,
    )

    assert client.writes == [TRACKING_ISSUE]


def test_opening_records_the_issue_number_on_the_notes_branch(
    untracked_plan_repository: ScratchRepository,
):
    """
    The opened issue's number is the plan's tracking issue on the notes branch.
    """
    opened = NewPlanTrackingIssue.open_and_record(
        plan_identifier=PLAN_IDENTIFIER,
        github=opening_client(),
        project_root=untracked_plan_repository.project_root,
    )

    published = yaml.safe_load(
        published_plan(untracked_plan_repository)[PlanDocument.MANIFEST]
    )
    assert opened == Issue.from_json(data=OPENED_ISSUE)
    assert published[ManifestKey.TRACKING_ISSUE.key] == opened.number


def test_a_plan_with_a_tracking_issue_is_refused_before_anything_is_sent(
    bootstrap_repository: ScratchRepository,
):
    """
    A plan recording a tracking issue gets no second one.
    """
    client = opening_client()

    with pytest.raises(TrackingIssueAlreadyRecordedError):
        NewPlanTrackingIssue.open_and_record(
            plan_identifier=PLAN_IDENTIFIER,
            github=client,
            project_root=bootstrap_repository.project_root,
        )

    assert client.writes == []


def test_a_plan_without_a_page_links_its_manifest_on_the_notes_branch(
    untracked_plan_repository: ScratchRepository,
):
    """
    A plan the plan site has no page for, as a private repository's, links its manifest
    on the notes branch instead.
    """
    untracked_plan_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB, content=""
    )
    client = opening_client()

    NewPlanTrackingIssue.open_and_record(
        plan_identifier=PLAN_IDENTIFIER,
        github=client,
        project_root=untracked_plan_repository.project_root,
    )

    notes_repository = SiteRepository.NOTES.value
    notes_branch = PersonalNotesLocation.resolve(
        project_root=untracked_plan_repository.project_root, environment=os.environ
    ).branch
    assert client.writes[0].body.plan_address == notes_repository.file_url(
        branch=Branch(repository=notes_repository, name=notes_branch),
        file_path=PlanDocument.MANIFEST.path_within_notes_branch(
            plan_identifier=PLAN_IDENTIFIER
        ),
    )


def test_a_plan_with_nowhere_to_link_is_refused_before_anything_is_sent(
    untracked_plan_repository: ScratchRepository,
):
    """
    With no page and a notes remote naming no GitHub repository, nothing is opened.
    """
    untracked_plan_repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB, content=""
    )
    untracked_plan_repository.resolve_notes_remote_to()
    client = opening_client()

    with pytest.raises(PlanAddressUnavailableError):
        NewPlanTrackingIssue.open_and_record(
            plan_identifier=PLAN_IDENTIFIER,
            github=client,
            project_root=untracked_plan_repository.project_root,
        )

    assert client.writes == []
