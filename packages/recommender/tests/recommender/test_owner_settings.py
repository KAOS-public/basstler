"""
Tests for basstler.recommender.owner_settings: what the owner may choose, and what holds
until they do.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pydantic
import pytest

from basstler.github.account import GitHubAccount
from basstler.recommender.exceptions import SettingFitsNoTarget
from basstler.recommender.owner_settings import (
    EntriesADay,
    OwnerSetting,
    OwnerSettings,
    PhdLeastShare,
    SettingIdentifier,
    SnoozeDays,
    ToolsMostShare,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

from .ranked_work_builders import daily_list_policy

SETTINGS = OwnerSettings.read_from(folder=DailyListDataset.MORNING_INPUTS.value)
"""
The dataset's settings: a confirmed least share and an unconfirmed list length.
"""

PAGE_ANSWER = PageDocumentPath(
    collection=PageCollection.SETTINGS, identifier="entries-a-day"
)
"""
The answer of the page that changed a setting.
"""


def morning_policy() -> PriorityPolicy:
    """
    :return: The dataset's policy with one least and one most share.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
    )


def test_a_setting_that_is_not_written_holds_its_recommended_value():
    """
    And is not confirmed.
    """
    assert SETTINGS.in_effect(kind=SnoozeDays) == SnoozeDays(value=7, confirmed=False)


def test_a_written_setting_holds():
    """
    Whether or not the owner confirmed it.
    """
    assert SETTINGS.in_effect(kind=EntriesADay) == EntriesADay(value=3)
    assert SETTINGS.in_effect(kind=PhdLeastShare).confirmed


def test_every_setting_is_known_by_its_own_identifier():
    """
    Each of the contract's names once.
    """
    assert sorted(kind().identifier for kind in OwnerSettings.every_kind) == sorted(
        SettingIdentifier
    )


@pytest.mark.parametrize("kind", OwnerSettings.every_kind)
def test_the_recommended_value_is_among_the_options(kind: type[OwnerSetting]):
    """
    So the page can mark it.
    """
    assert kind.recommended_value in [option.value for option in kind.options]


def test_a_chosen_share_replaces_the_policys():
    """
    The least share of the one area that has one; the most share stays.
    """
    applied = SETTINGS.applied_to(policy=morning_policy())

    assert applied.leading_target.least_point_share_of_the_week == 0.6
    assert applied.capped_target == morning_policy().capped_target


def test_a_policys_own_share_is_shown_until_one_is_chosen():
    """
    Rather than the recommended one, which the list would not be made by.
    """
    policy = OwnerSettings(settings=(ToolsMostShare(value=0.4),)).applied_to(
        policy=morning_policy()
    )

    [shown] = [
        setting
        for setting in OwnerSettings().in_effect_under(policy=policy)
        if isinstance(setting, ToolsMostShare)
    ]

    assert (shown.value, shown.confirmed) == (0.4, False)


def test_a_share_several_areas_could_mean_changes_nothing_and_is_reported():
    """
    The daily-list policy gives two areas a least share.
    """
    policy = daily_list_policy()

    assert SETTINGS.applied_to(policy=policy) == policy
    assert SETTINGS.findings_under(policy=policy) == (
        SettingFitsNoTarget(setting_name=SettingIdentifier.PHD_LEAST_SHARE),
    )


def test_a_new_choice_replaces_the_earlier_one_of_its_kind():
    """
    The others stay.
    """
    changed = SETTINGS.with_setting(changed=EntriesADay(value=7, confirmed=True))

    assert changed.in_effect(kind=EntriesADay).value == 7
    assert changed.in_effect(kind=PhdLeastShare) == SETTINGS.in_effect(
        kind=PhdLeastShare
    )
    assert len(changed.settings) == len(SETTINGS.settings)


def test_settings_are_read_back_as_written(tmp_path: Path):
    """
    Through the file the engine reads.
    """
    TextFile(path=tmp_path / OwnerSettings.file_name).write(
        text=json.dumps(SETTINGS.to_json())
    )

    assert OwnerSettings.read_from(folder=tmp_path) == SETTINGS


def test_the_accounts_whose_issues_go_first_are_kept_when_a_setting_changes(
    tmp_path: Path,
):
    """
    The file names each by its login alone, and nobody by default.
    """
    TextFile(path=tmp_path / OwnerSettings.file_name).write(
        text=json.dumps({"priority_issue_authors": ["bakery-client"]})
    )
    settings = OwnerSettings.read_from(folder=tmp_path)

    changed = settings.with_setting(
        changed=EntriesADay(value=7, page_answer=PAGE_ANSWER)
    )
    changed.write_to(folder=tmp_path)
    kept = OwnerSettings.read_from(folder=tmp_path).without_answers(
        withdrawn=(PAGE_ANSWER,)
    )

    assert kept == settings
    assert kept.priority_issue_authors == (GitHubAccount(login="bakery-client"),)
    assert OwnerSettings().priority_issue_authors == ()


@pytest.mark.parametrize(
    "setting",
    [
        {"id": "entries_a_day", "value": 0},
        {"id": "phd_least_share", "value": 1.5},
        {"id": "tools_scope", "value": "some-tools"},
        {"id": "entries_per_day", "value": 5},
        {"id": "entries_a_day", "value": 5, "sure": True},
    ],
)
def test_a_setting_no_list_can_be_made_by_is_refused(setting: dict[str, Any]):
    """
    No entries, more than the whole week, an unknown value, name or key.
    """
    with pytest.raises(pydantic.ValidationError):
        OwnerSettings.from_json(data={"settings": [setting]})
