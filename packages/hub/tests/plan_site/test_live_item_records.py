"""
Tests for a plan page's item records: what the build writes beside the page, what the
local server answers live, and what the open page shows once it re-reads them.
"""

from __future__ import annotations

import json
import threading
from functools import partial
from collections.abc import Iterator
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
import yaml
from playwright.sync_api import Page, Route, expect

from basstler.environment import GitHubCredentialVariable
from basstler.git.revision import UnresolvedRevision
from basstler.github.client import GitHubResponse, HttpMethod
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.git_objects import EncodedContent
from basstler.github.pull_request_record import PullRequestField
from basstler.github.pull_request_state import LiveState
from basstler.github.repository import PullRequestReference
from basstler.locations import ProjectLocation
from basstler.plan.model import ItemStatus, PlanDocument
from basstler.plan.structure import Plan
from basstler.plan_site.__main__ import PlanSource, RepositorySite, SiteFile
from basstler.plan_site.cards import DraftRecheckAttribute, LiveStateAttribute
from basstler.plan_site.hub import SiteAddress
from basstler.plan_site.item_records import ItemRecord, PlanItemRecords
from basstler.plan_site.live_state_display import LiveStateDisplay
from basstler.plan_site.local_server import LocalSiteServer, PlanItemRecordsRead
from basstler.plan_site.local_site import LocalSite, SiteBuild
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile
from basstler_testing.constants.site import SitePlan, SiteSampleText
from basstler_testing.github.pull_request_api import api_pull_request
from basstler_testing.plan.first_plan import (
    ELSEWHERE_PULL_REQUEST,
    FIRST_PLAN,
    PLAN_REPOSITORY,
)

from .test_build_site import NOTES_REPOSITORY
from .test_local_server import RecordedGitHub, request
from .test_local_site import SettableClock, run_at_once

SECOND_PLAN_SOURCE = PlanSource.from_directory(directory=SitePlan.SECOND.directory)
"""
The second plan's manifest, whose one item has not started.
"""

STARTED_PULL_REQUEST = PullRequestReference(repository=PLAN_REPOSITORY, number=9)
"""
The pull request the second plan's item is opened as once it starts.
"""


def second_plan_started() -> dict[str, Any]:
    """
    :return: The second plan's manifest once its item started on
        :data:`STARTED_PULL_REQUEST`.
    """
    manifest = yaml.safe_load(yaml.safe_dump(SECOND_PLAN_SOURCE.manifest))
    (started,) = manifest["items"]
    started["status"] = ItemStatus.IN_PROGRESS.value
    started["pull_request_number"] = STARTED_PULL_REQUEST.number
    return manifest


# %% an item's record


def test_an_item_s_record_names_its_pull_request_in_the_item_s_own_repository():
    """
    An item opened on another repository than the plan's has its pull request there.
    """
    elsewhere = FIRST_PLAN.items[2]

    record = ItemRecord.from_item(plan=FIRST_PLAN, item=elsewhere)

    assert record == ItemRecord(
        anchor=elsewhere.anchor,
        status=elsewhere.status,
        pull_request=ELSEWHERE_PULL_REQUEST,
    )


def test_an_item_without_a_pull_request_has_none_in_its_record():
    """
    An item not started yet names no pull request.
    """
    second_plan = Plan.from_mapping(data=SECOND_PLAN_SOURCE.manifest)
    (not_started,) = second_plan.items

    record = ItemRecord.from_item(plan=second_plan, item=not_started)

    assert record.pull_request is None


# %% what the build writes


def test_the_build_writes_each_plan_s_records_as_its_manifest_states_them(
    site: RepositorySite, tmp_path: Path
):
    """
    A merged item the page shows as done keeps its manifest status in the records, so
    the open page compares like with like.
    """
    site.build(output=tmp_path)
    written = TextFile(
        path=tmp_path / str(NOTES_REPOSITORY) / SitePlan.FIRST / SiteFile.ITEM_RECORDS
    ).read()
    first_plan_source = PlanSource.from_directory(directory=SitePlan.FIRST.directory)

    assert json.loads(written) == (
        PlanItemRecords.from_plan(
            plan=Plan.from_mapping(data=first_plan_source.manifest)
        ).to_json()
    )


# %% what the local server answers


@dataclass(frozen=True, kw_only=True)
class BuiltItemRecords(SiteBuild):
    """
    Writes the first plan's page and no item records.
    """

    def build(self, *, output: Path) -> str | None:
        plan_directory = output / str(NOTES_REPOSITORY) / SitePlan.FIRST
        plan_directory.mkdir(parents=True)
        TextFile(path=plan_directory / SiteFile.PAGE).write(text="the first plan")
        TextFile(path=plan_directory / SiteFile.ITEM_RECORDS).write(
            text=json.dumps(PlanItemRecords(records=()).to_json())
        )
        return None


@pytest.fixture
def notes_github() -> RecordedGitHub:
    """
    GitHub, answering every read as a test sets it.
    """
    return RecordedGitHub()


@pytest.fixture
def records_server(
    notes_github: RecordedGitHub, tmp_path: Path
) -> Iterator[LocalSiteServer]:
    """
    :return: A server over :class:`BuiltItemRecords`, reading GitHub through *notes_github*.
    """
    server = LocalSiteServer(
        site=LocalSite(
            site_build=BuiltItemRecords(),
            directory=tmp_path,
            clock=SettableClock(),
            start_rebuild=run_at_once,
        ),
        port=0,
        github=notes_github,
    )
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    request(server)
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


RECORDS_PATH = (
    f"/{NOTES_REPOSITORY}/{SitePlan.FIRST}/{SiteFile.ITEM_RECORDS.as_posix()}"
)
"""
Where the first plan's page asks the local server for its item records.
"""


def test_the_server_answers_a_page_s_records_from_the_notes_branch_now(
    records_server: LocalSiteServer, notes_github: RecordedGitHub
):
    """
    The records path is answered from the manifest GitHub holds on the notes branch, not
    from the build, so a page sees a started item without a rebuild.
    """
    manifest_text = yaml.safe_dump(second_plan_started())
    notes_github.answer = GitHubResponse(
        body={"content": EncodedContent.encode(text=manifest_text)}
    )

    status, body, _ = request(records_server, path=RECORDS_PATH)

    read = PlanItemRecordsRead.from_request(request_path=RECORDS_PATH)
    assert (status, json.loads(body), notes_github.paths) == (
        HTTPStatus.OK,
        PlanItemRecords.from_manifest(manifest_text=manifest_text).to_json(),
        [read.manifest_path(notes_branch_name=records_server.notes_branch_name)],
    )


def test_a_manifest_github_does_not_show_is_answered_with_the_build_s_records(
    records_server: LocalSiteServer, notes_github: RecordedGitHub
):
    """
    When GitHub refuses the manifest, the page gets the records the build wrote.
    """
    notes_github.answer = GitHubResponse(
        body=None,
        failure=GitHubRequestFailed.from_status(
            status=HTTPStatus.NOT_FOUND,
            detail="Not Found",
            method=HttpMethod.GET,
            path=PlanItemRecordsRead.from_request(
                request_path=RECORDS_PATH
            ).manifest_path(notes_branch_name=records_server.notes_branch_name),
            credential_origin=GitHubCredentialVariable.GH_TOKEN,
        ),
    )

    status, body, _ = request(records_server, path=RECORDS_PATH)

    assert (status, json.loads(body)) == (
        HTTPStatus.OK,
        PlanItemRecords(records=()).to_json(),
    )


def test_a_read_names_the_plan_s_manifest_on_the_notes_branch():
    """
    The records path names the plan whose manifest the server reads.
    """
    read = PlanItemRecordsRead.from_request(request_path=RECORDS_PATH)

    manifest = ProjectLocation.PLANS / SitePlan.FIRST / PlanDocument.MANIFEST
    assert read.manifest_path(
        notes_branch_name=PersonalNotesSetting.BRANCH.default
    ) == (
        NOTES_REPOSITORY.contents_path(
            file_path=manifest.as_posix(),
            revision=UnresolvedRevision(expression=PersonalNotesSetting.BRANCH.default),
        )
    )


@pytest.mark.parametrize(
    "path",
    [
        f"/{NOTES_REPOSITORY}/{SitePlan.FIRST}/",
        f"/{NOTES_REPOSITORY}/{SitePlan.FIRST}/other.json",
        f"/{NOTES_REPOSITORY}/{SiteFile.ITEM_RECORDS.as_posix()}",
        f"/{NOTES_REPOSITORY}/%2E%2E/{SiteFile.ITEM_RECORDS.as_posix()}",
        f"/{NOTES_REPOSITORY}/../{SiteFile.ITEM_RECORDS.as_posix()}",
    ],
    ids=["page", "other-file", "no-plan", "encoded-parent", "parent"],
)
def test_no_other_path_is_a_read_of_item_records(path: str):
    """
    Only a plan's records file is answered from the notes branch.
    """
    assert PlanItemRecordsRead.from_request(request_path=path) is None


# %% what the open page shows


def fulfil_with_json(route: Route, text: str) -> None:
    """
    :param route: A request the page made.
    :param text: The JSON to answer it with, readable from any origin.
    """
    route.fulfill(
        status=HTTPStatus.OK,
        headers={"Access-Control-Allow-Origin": "*"},
        content_type="application/json",
        body=text,
    )


def open_second_plan_page(page: Page, output: Path, records: PlanItemRecords) -> None:
    """
    Open the second plan's built page, with *records* answering its records' address and
    an open draft answering :data:`STARTED_PULL_REQUEST`, and wait for the re-check.
    """
    records_url = SiteAddress(site_url=SiteSampleText.SITE_URL).plan_file_url(
        repository=NOTES_REPOSITORY,
        plan_identifier=SitePlan.SECOND,
        file=SiteFile.ITEM_RECORDS,
    )
    page.route(SiteSampleText.SITE_URL + "**", lambda route: route.abort())
    page.route(
        records_url, partial(fulfil_with_json, text=json.dumps(records.to_json()))
    )
    draft = api_pull_request(STARTED_PULL_REQUEST, {PullRequestField.DRAFT: True})
    page.route(
        STARTED_PULL_REQUEST.api_url, partial(fulfil_with_json, text=json.dumps(draft))
    )
    page.goto(
        (output / str(NOTES_REPOSITORY) / SitePlan.SECOND / SiteFile.PAGE).as_uri()
    )
    page.wait_for_selector(f"[{DraftRecheckAttribute.FINISHED}]", state="attached")


@pytest.fixture
def started_page(site: RepositorySite, browser_page: Page, tmp_path: Path) -> Page:
    """
    The second plan's page, opened as built while its records say its item started.
    """
    site.build(output=tmp_path)
    started = PlanItemRecords.from_plan(
        plan=Plan.from_mapping(data=second_plan_started())
    )
    open_second_plan_page(browser_page, tmp_path, started)
    return browser_page


def test_an_item_that_started_shows_its_new_status(started_page: Page):
    """
    A card whose record changed status shows the new status chip.
    """
    (item,) = Plan.from_mapping(data=SECOND_PLAN_SOURCE.manifest).items
    shown = LiveStateDisplay().status_chips[ItemStatus.IN_PROGRESS]

    status_chip = started_page.locator(
        f"#{item.anchor} [{LiveStateAttribute.STATUS_CHIP}]"
    )

    expect(status_chip).to_have_text(shown.label)
    expect(status_chip).to_have_class(f"chip {shown.tone}")


def test_an_item_that_started_moves_between_the_status_counts(started_page: Page):
    """
    The page's counts follow the changed status.
    """
    counts = [
        started_page.locator(
            f'[{LiveStateAttribute.STATUS_COUNT}="{status.value}"]'
        ).inner_text()
        for status in (ItemStatus.NOT_STARTED, ItemStatus.IN_PROGRESS)
    ]

    assert counts == ["0", "1"]


def test_an_item_s_new_pull_request_shows_with_its_live_state(started_page: Page):
    """
    A pull request the build did not know gets a chip, whose state is read live.
    """
    (item,) = Plan.from_mapping(data=SECOND_PLAN_SOURCE.manifest).items
    draft = LiveStateDisplay().state_chips[LiveState.OPEN_DRAFT]

    chip = started_page.locator(f"#{item.anchor} [{LiveStateAttribute.PULL_REQUEST}]")

    expect(chip).to_have_text(f"#{STARTED_PULL_REQUEST.number} · {draft.label}")
    expect(chip).to_have_attribute("href", STARTED_PULL_REQUEST.url)


def test_records_the_build_already_shows_change_nothing(
    site: RepositorySite, browser_page: Page, tmp_path: Path
):
    """
    Records equal to the build's leave every card as built.
    """
    site.build(output=tmp_path)
    as_built = PlanItemRecords.from_plan(
        plan=Plan.from_mapping(data=SECOND_PLAN_SOURCE.manifest)
    )
    (item,) = as_built.records
    not_started = LiveStateDisplay().status_chips[ItemStatus.NOT_STARTED]

    open_second_plan_page(browser_page, tmp_path, as_built)

    card = browser_page.locator(f"#{item.anchor}")
    expect(card.locator(f"[{LiveStateAttribute.STATUS_CHIP}]")).to_have_text(
        not_started.label
    )
    expect(card.locator(f"[{LiveStateAttribute.PULL_REQUEST}]")).to_have_count(0)
