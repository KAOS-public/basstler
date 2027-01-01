"""
Tests for setup/feature_tips.py: the new features' hints as Claude Code spinner tips,
and whether the user's settings name the file holding them.
"""

from __future__ import annotations

import json
from pathlib import Path

import pydantic
import pytest
from annotated_types import MaxLen

from basstler.environment import UserDirectoryVariable
from basstler.github.release_version import ReleaseVersion
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.package_map import Distribution
from basstler.playbook.feature_hint import FeatureHint
from basstler.playbook.playbook import PlaybookFile
from basstler.setup.feature_tips import (
    FeatureTips,
    FeatureTipsSetup,
    SpinnerTip,
    SpinnerTipsFile,
    SpinnerTipsSettings,
    TipsOverride,
    write_feature_tips,
)
from basstler.setup.locations import SetupUserDataLocation
from basstler.setup.report import CheckStatus
from basstler.text_file import TextFile

from basstler_testing.constants.paths import PlaybookSnippet

ITEM_MODE_HINT = FeatureHint(
    feature="item-mode", usage="Pin how kickoff runs with /plan-item-mode."
)
"""
A hint a release declares.
"""

UPSTREAM_REVIEWS_HINT = FeatureHint(
    feature="upstream-reviews", usage="Read upstream CI."
)
"""
Another hint the same release declares.
"""


def write_settings(path: Path, settings: SpinnerTipsSettings) -> Path:
    """
    Write *settings* as a Claude Code settings file at *path*.

    :return: *path*.
    """
    TextFile(path=path).write(text=json.dumps(settings.to_json()))
    return path


# %% the tips


def test_each_hint_becomes_a_tip_keyed_by_its_feature():
    """
    Each hint becomes a tip keyed by its feature.
    """
    tips = FeatureTips(
        hints=(ITEM_MODE_HINT, UPSTREAM_REVIEWS_HINT), release=None
    ).tips_file()
    assert [tip.identifier for tip in tips.tips] == [
        ITEM_MODE_HINT.feature,
        UPSTREAM_REVIEWS_HINT.feature,
    ]


@pytest.mark.parametrize(
    ("release", "expected"),
    [
        (
            ReleaseVersion(major=4, minor=13, patch=0),
            f"New in {Distribution.META_PACKAGE} 4.13.0: {UPSTREAM_REVIEWS_HINT.usage}",
        ),
        (None, f"New in {Distribution.META_PACKAGE}: {UPSTREAM_REVIEWS_HINT.usage}"),
    ],
)
def test_a_tip_names_the_release_when_there_is_one(release, expected):
    """
    A tip names the release when there is one.
    """
    (tip,) = (
        FeatureTips(hints=(UPSTREAM_REVIEWS_HINT,), release=release).tips_file().tips
    )
    assert tip.text == expected


def test_a_release_without_hints_writes_no_tips():
    """
    A release without hints writes no tips.
    """
    assert FeatureTips(hints=(), release=None).tips_file() == SpinnerTipsFile(tips=())


def test_a_tip_identifier_longer_than_claude_code_accepts_is_refused():
    """
    A tip identifier longer than claude code accepts is refused.
    """
    (longest,) = (
        constraint.max_length
        for constraint in SpinnerTip.__pydantic_fields__["identifier"].metadata
        if isinstance(constraint, MaxLen)
    )
    with pytest.raises(pydantic.ValidationError):
        SpinnerTip(id="x" * (longest + 1), text="A tip.")


# %% the user's settings


def test_settings_naming_the_tips_file_show_the_tips(tmp_path):
    """
    Settings naming the tips file show the tips.
    """
    tips_file = tmp_path / "feature-tips.json"
    settings = write_settings(
        tmp_path / "settings.json",
        SpinnerTipsSettings(spinnerTipsOverride=TipsOverride(tipsFile=str(tips_file))),
    )
    assert (
        FeatureTipsSetup(user_settings=settings, tips_file=tips_file).status().status
        is CheckStatus.OK
    )


def test_settings_naming_the_tips_file_under_the_home_directory_show_the_tips(
    tmp_path, monkeypatch
):
    """
    Settings naming the tips file under the home directory show the tips.
    """
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    tips_file = tmp_path / "feature-tips.json"
    settings = write_settings(
        tmp_path / "settings.json",
        SpinnerTipsSettings(
            spinnerTipsOverride=TipsOverride(tipsFile="~/feature-tips.json")
        ),
    )
    assert (
        FeatureTipsSetup(user_settings=settings, tips_file=tips_file).status().status
        is CheckStatus.OK
    )


def test_settings_without_a_tips_file_are_told_what_to_add(tmp_path):
    """
    Settings without a tips file are told what to add.
    """
    tips_file = tmp_path / "feature-tips.json"
    settings = write_settings(tmp_path / "settings.json", SpinnerTipsSettings())
    status = FeatureTipsSetup(user_settings=settings, tips_file=tips_file).status()
    wanted = SpinnerTipsSettings(
        spinnerTipsOverride=TipsOverride(tipsFile=str(tips_file))
    )
    assert status.status is CheckStatus.INFORMATIONAL
    assert json.dumps(wanted.to_json()) in status.detail


def test_missing_settings_are_told_what_to_add(tmp_path):
    """
    Missing settings are told what to add.
    """
    tips_file = tmp_path / "feature-tips.json"
    status = FeatureTipsSetup(
        user_settings=tmp_path / "settings.json", tips_file=tips_file
    ).status()
    wanted = SpinnerTipsSettings(
        spinnerTipsOverride=TipsOverride(tipsFile=str(tips_file))
    )
    assert status.status is CheckStatus.INFORMATIONAL
    assert json.dumps(wanted.to_json()) in status.detail


def test_settings_naming_another_tips_file_are_told_it_is_another(tmp_path):
    """
    Settings naming another tips file are told it is another.
    """
    other_tips_file = tmp_path / "my-tips.json"
    settings = write_settings(
        tmp_path / "settings.json",
        SpinnerTipsSettings(
            spinnerTipsOverride=TipsOverride(tipsFile=str(other_tips_file))
        ),
    )
    status = FeatureTipsSetup(
        user_settings=settings, tips_file=tmp_path / "feature-tips.json"
    ).status()
    assert status.status is CheckStatus.INFORMATIONAL
    assert str(other_tips_file) in status.detail


def test_a_cloud_session_is_informed(tmp_path):
    """
    A cloud session is informed.
    """
    status = FeatureTipsSetup(
        user_settings=tmp_path / "settings.json",
        tips_file=tmp_path / "feature-tips.json",
        in_cloud_session=True,
    ).status()
    assert status.status is CheckStatus.INFORMATIONAL


# %% the command


def test_the_command_writes_the_playbooks_hints_as_tips(tmp_path, monkeypatch):
    """
    The command writes the playbooks hints as tips.
    """
    project_root = tmp_path / "project"
    project_root.mkdir()
    TextFile(path=project_root / ProjectLocation.PLAYBOOK).write(
        text=TextFile(
            path=PlaybookSnippet.FEATURE_HINTS / ProjectLocation.PLAYBOOK
        ).read()
    )
    monkeypatch.setenv(ClaudeCodeVariable.PROJECT_DIRECTORY, str(project_root))
    monkeypatch.setenv(UserDirectoryVariable.DATA_HOME.variable, str(tmp_path / "data"))

    write_feature_tips()

    written = TextFile(
        path=tmp_path / "data" / SetupUserDataLocation.FEATURE_TIPS
    ).read()
    expected = FeatureTips(
        hints=PlaybookFile(project_root=project_root)
        .read()
        .components_of(kind=FeatureHint),
        release=ReleaseVersion.installed(distribution=Distribution.NOTES),
    ).tips_file()
    assert json.loads(written) == expected.to_json()
