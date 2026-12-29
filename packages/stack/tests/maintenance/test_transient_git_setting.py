"""
Tests for putting a git setting in force for a process without writing it anywhere.
"""

from __future__ import annotations

import os
import subprocess

import pytest

from basstler.bash import LocatedProgram
from basstler.git.commands import TransientGitSetting
from basstler.git.exceptions import SettingKeyWithEqualsSign

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.scratch_repository import ScratchRepository

# %% settings git sees


def test_a_setting_added_on_top_of_another_leaves_both_in_force(
    scratch_repository: ScratchRepository,
):
    """
    Each setting takes the next free index, so one added later never replaces one
    already in the environment.
    """
    settings = [
        TransientGitSetting(key="basstler.first", value="one"),
        TransientGitSetting(key="basstler.second", value="two"),
    ]
    environment = dict(os.environ)
    for setting in settings:
        environment |= setting.variables(environment=environment)

    values = [
        subprocess.run(
            [
                LocatedProgram.GIT,
                GitSubcommand.CONFIGURATION,
                GitOption.GET,
                setting.key,
            ],
            cwd=scratch_repository.project_root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
        for setting in settings
    ]

    assert values == [setting.value for setting in settings]


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_setting_is_in_force_with_an_old_git(scratch_repository: ScratchRepository):
    """
    Git before 2.31 does not read ``GIT_CONFIG_COUNT``.
    """
    setting = TransientGitSetting(key="basstler.first", value="it's one")

    value = subprocess.run(
        [LocatedProgram.GIT, GitSubcommand.CONFIGURATION, GitOption.GET, setting.key],
        cwd=scratch_repository.project_root,
        env={**os.environ, **setting.variables(environment=os.environ)},
        capture_output=True,
        encoding="utf-8",
    ).stdout.strip()

    assert value == setting.value


def test_a_key_git_would_cut_short_is_refused():
    """
    Git would put another setting in force, or refuse every command.
    """
    with pytest.raises(SettingKeyWithEqualsSign):
        TransientGitSetting(key="url.https://host/?a=b.insteadof", value="value")


def test_a_setting_is_written_to_no_config_file(
    scratch_repository: ScratchRepository,
):
    """
    Git outside the environment the setting was added to does not see it.
    """
    setting = TransientGitSetting(key="basstler.unwritten", value="value")
    subprocess.run(
        [LocatedProgram.GIT, GitSubcommand.CONFIGURATION, GitOption.GET, setting.key],
        cwd=scratch_repository.project_root,
        env={**os.environ, **setting.variables(environment=os.environ)},
        check=True,
    )

    unwritten = scratch_repository.run_git_allowing_failure(
        GitSubcommand.CONFIGURATION, GitOption.GET, setting.key
    )

    assert unwritten.returncode != 0
