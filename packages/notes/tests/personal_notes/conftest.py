"""
The clones the tests of finding a session's notes share.
"""

from __future__ import annotations

import pytest

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.scratch_repository import ScratchRepository

# %% a clone no setting points anywhere


@pytest.fixture
def unconfigured_clone(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: The scratch repository of a session on the user's own computer, whose notes
        remote no setting names and whose origin holds notes and no pointer.
    """
    monkeypatch.delenv(ClaudeCodeVariable.REMOTE, raising=False)
    notes_repository.run_git(
        GitSubcommand.CONFIGURATION,
        GitOption.UNSET,
        PersonalNotesSetting.REMOTE.git_config_key,
    )
    notes_repository.publish_origin_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "origin's own notes"}
    )
    return notes_repository
