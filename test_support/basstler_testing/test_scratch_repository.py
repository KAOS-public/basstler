"""
Tests for :mod:`basstler_testing.scratch_repository`: that a scratch repository works
the same whatever the machine's own git settings are.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.environment import GitVariable
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository


@pytest.mark.parametrize(
    "setting",
    [GitConfigurationKey.SIGNED_COMMITS, GitConfigurationKey.AUTOMATIC_MAINTENANCE],
)
def test_a_scratch_repository_overrules_the_users_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, setting: str
):
    """
    A user who signs every commit, or has git maintain every repository, turned both on
    for the whole machine.
    """
    monkeypatch.setenv(
        GitVariable.GLOBAL_CONFIGURATION,
        DatasetLocation.SIGNING_WITH_UPKEEP_GIT_SETTINGS.value.as_posix(),
    )

    repository = ScratchRepository.create(parent_directory=tmp_path)
    effective = repository.run_git(
        GitSubcommand.CONFIGURATION, GitOption.GET, setting
    ).stdout.strip()

    assert effective == "false"
