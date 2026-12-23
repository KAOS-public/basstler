"""
A clone with personal notes for the tests of what reads them.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.locations import ProjectLocation
from basstler.shared_read import SharedRead
from basstler.shell_configuration import PersonalNotesSetting

from basstler_testing.scratch_repository import ScratchRepository


@pytest.fixture
def notes_repository(
    scratch_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: A scratch repository whose configured notes remote has the notes branch,
        in an environment naming none of the notes' settings and a process that read
        nothing yet.
    """
    for setting in PersonalNotesSetting:
        monkeypatch.delenv(setting.environment_variable, raising=False)
    monkeypatch.setattr(SharedRead, "answers", {})
    scratch_repository.write(relative_path="README.md", content="scratch\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES_DOCUMENT: "- a rule\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


@pytest.fixture
def git_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """
    :return: Every git command a runner starts, in order.
    """
    calls: list[tuple[str, ...]] = []
    attempt = GitCommandRunner.attempt

    def record(
        runner: GitCommandRunner,
        *arguments: str,
        environment: Mapping[str, str] | None = None,
        strip_output: bool = True,
    ) -> GitCommandResult:
        """
        Note the command and run it.
        """
        calls.append(arguments)
        return attempt(
            runner, *arguments, environment=environment, strip_output=strip_output
        )

    monkeypatch.setattr(GitCommandRunner, "attempt", record)
    return calls
