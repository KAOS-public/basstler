"""
Tests for a whole morning: the documents the commands make are what the page shows, and
what is tapped on it is what the commands collect.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import expect

from basstler.plan_site.daily_page_command import collect_answers
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.goals import GoalState
from basstler.recommender.page_document import PageCollection
from basstler.recommender.page_documents import (
    NeedCountDocument,
    SettingDocument,
)
from basstler.recommender.page_export import PageExport
from basstler.recommender.private_files import AnsweredFiles
from basstler.recommender.work_reference import WorkReferenceText
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PriorityPolicyFile
from basstler_testing.copied_page import CopiedPage

from ..plan_site.test_daily_page import MONDAY, PageMaking
from .fake_database import FakeDatabase
from .trial_page import ButtonName, Device, PagePart, TrialPage


@pytest.fixture
def morning(tmp_path: Path) -> PageMaking:
    """
    :return: The dataset's morning, its page made.
    """
    morning = PageMaking(folder=tmp_path)
    morning.make()
    return morning


@pytest.fixture
def made_page(morning: PageMaking, device: Device) -> TrialPage:
    """
    :return: The page over the morning's documents, loaded.
    """
    collections: dict[str, dict] = {}
    exported = PageExport.read_from(folder=morning.page)
    for path, content in exported.contents.items():
        collections.setdefault(path.collection, {})[path.identifier] = content
    device.database.answer_everything_from(other=FakeDatabase(collections=collections))
    page = device.new_tab()
    page.load()
    return page


# %% what is shown


def test_the_page_shows_the_list_and_the_questions_made(
    morning: PageMaking, made_page: TrialPage
):
    """
    Each entry in its place, with its first reason unfolded.
    """
    [question] = [
        content
        for path, content in PageExport.read_from(folder=morning.page).contents.items()
        if path.collection is PageCollection.QUESTIONS
    ]

    expect(made_page.titles()).to_have_text([entry.title for entry in morning.entries])
    for entry in morning.entries:
        expect(made_page.page.get_by_text(entry.reasons[0].text).first).to_be_visible()
    expect(made_page.page.locator("#question-entries h3")).to_have_text(
        [question["title"]]
    )


def test_the_page_shows_the_weeks_made(morning: PageMaking, made_page: TrialPage):
    """
    One row for each week, and every goal by its name.
    """
    made_page.open_part(part=PagePart.WEEKS)

    expect(made_page.page.locator("#week-rows > li.week")).to_have_count(
        len(morning.weeks.weeks)
    )
    for goal in morning.weeks.goals:
        expect(
            made_page.section(name="The coming weeks").get_by_text(goal.title).first
        ).to_be_visible()


def test_the_page_shows_the_settings_and_the_needs_made(
    morning: PageMaking, made_page: TrialPage
):
    """
    Every setting by its title, and every need in its place.
    """
    made_page.open_part(part=PagePart.YOU)
    settings = morning.documents(
        collection=PageCollection.SETTINGS, kind=SettingDocument
    )
    needs = morning.documents(
        collection=PageCollection.NEED_COUNTS, kind=NeedCountDocument
    )

    for setting in settings.values():
        expect(made_page.page.get_by_text(setting.title).first).to_be_visible()
    expect(made_page.page.locator("#need-count-entries > li")).to_contain_text(
        [need.title for need in sorted(needs.values(), key=lambda need: need.order)]
    )


# %% what is collected


def test_what_is_tapped_reaches_the_private_files(
    morning: PageMaking, made_page: TrialPage
):
    """
    A goal decided on, and an entry put off.
    """
    made_page.page.locator("#question-entries").get_by_role(
        "button", name="Yes", exact=True
    ).click()
    made_page.tap(name=ButtonName.NOT_NOW)
    made_page.wait_for_writes(count=2)

    exported = morning.folder / "tapped"
    for collection, documents in made_page.database.collections.items():
        folder = exported / collection
        folder.mkdir(parents=True)
        for identifier, content in documents.items():
            TextFile(path=folder / f"{identifier}.json").write(text=json.dumps(content))
    CopiedPage(folder=exported).state_whole()
    collect_answers(
        private_folder=morning.private,
        policy=PriorityPolicyFile.MORNING.value,
        exported=exported,
        day=datetime.now(tz=UTC).date(),
    )

    goals = OwnerKnowledge.read_from(folder=morning.private).goals.goals
    assert {goal.state for goal in goals} == {GoalState.ACTIVE}
    snoozed = AnsweredFiles.read_from(folder=morning.private).snoozed.last_about(
        work_name=WorkReferenceText().caseless_name_of(
            reference=morning.entries[0].work
        )
    )
    assert snoozed.until == MONDAY + timedelta(days=7)
