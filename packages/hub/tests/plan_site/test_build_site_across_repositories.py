"""
Tests for :class:`basstler.plan_site.__main__.HubSite`: a plan depending on an item in
another listed repository's notes.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from basstler.github.repository import Repository
from basstler.plan.model import ManifestKey, PlanDocument
from basstler.plan.structure import Plan
from basstler.plan_site.__main__ import HubSite, SiteFile
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.publication_scope import EveryRepository
from basstler.recommender.priority_policy import DefaultPriorityPolicy
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.fixture_plans import ForeignItemId, fixture_manifest
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.plan.other_repository_notes import (
    NotesRepository,
    item_in_other_repository,
    publish_fixture_plans,
)
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource

from .test_build_site import link_to

# %% the dependent repository listed before the one it depends on

DEPENDENCY = item_in_other_repository(ForeignItemId.READY)
"""
The item of :attr:`NotesRepository.OTHER`'s notes the dependent plan depends on.
"""

DEPENDENT_MANIFEST = minimal_plan(
    items=[manifest_item("waiting", depends_on=[DEPENDENCY.text])]
)
"""
The plan :attr:`NotesRepository.THIS`'s notes hold, depending on :data:`DEPENDENCY`.
"""


RESPELLED_MANIFEST = minimal_plan(
    items=[
        manifest_item(
            "waiting",
            depends_on=[
                replace(
                    DEPENDENCY,
                    notes_repository=Repository.parse(
                        text=NotesRepository.OTHER.upper()
                    ),
                ).text
            ],
        )
    ]
)
"""
:data:`DEPENDENT_MANIFEST`, naming the other repository in another letter case.
"""


@pytest.fixture
def remotes(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """
    A directory standing in for GitHub, holding both repositories' notes, the dependent
    plan's manifest being the one the test names.
    """
    manifest = request.param
    remotes = tmp_path / "remotes"
    publish_fixture_plans(remotes)
    publish_notes(
        remotes,
        NotesRepository.THIS.repository,
        {
            Path(manifest[ManifestKey.IDENTIFIER.key])
            / PlanDocument.MANIFEST: yaml.safe_dump(manifest)
        },
    )
    return remotes


@pytest.mark.parametrize(
    "remotes", [DEPENDENT_MANIFEST, RESPELLED_MANIFEST], indirect=True
)
def test_a_plan_page_links_a_dependency_in_another_listed_repository(
    remotes: Path, pull_request_source: RecordedPullRequestSource, tmp_path: Path
):
    """
    The dependent repository is listed first, and its page still links the item's card
    on the other repository's plan page.
    """
    address = SiteAddress(site_url=SiteSampleText.SITE_URL)
    site = HubSite(
        address=address,
        pull_request_source=pull_request_source,
        hub=PlanHub(
            registry=str(NotesRepository.THIS.repository),
            repositories=[str(NotesRepository.THIS), str(NotesRepository.OTHER)],
        ),
        publication_scope=EveryRepository(),
        remote_root=str(remotes),
        priority_policy=DefaultPriorityPolicy.read_shipped(),
    )
    output = tmp_path / "site"

    site.build(output=output)

    page = (
        output
        / str(NotesRepository.THIS.repository)
        / DEPENDENT_MANIFEST[ManifestKey.IDENTIFIER.key]
        / SiteFile.PAGE
    ).read_text(encoding="utf-8")
    dependency_item = Plan.from_mapping(
        data=fixture_manifest(DEPENDENCY.plan_id)
    ).items_by_identifier[DEPENDENCY.item_identifier]
    card_url = address.plan_url(
        repository=NotesRepository.OTHER.repository, plan_identifier=DEPENDENCY.plan_id
    )
    assert link_to(f"{card_url}#{dependency_item.anchor}") in page
