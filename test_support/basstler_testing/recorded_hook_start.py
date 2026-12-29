"""
The start of a hook, recorded for the tests of what the hook leaves running.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from basstler.bash import Bash
from basstler.environment import GitCheckoutVariable

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import GitHook, ScratchRepository


@dataclass(frozen=True, kw_only=True)
class RecordedHookStart:
    """
    The start of a hook that ``dataset/environment-recording-hook.sh`` recorded.
    """

    repository: ScratchRepository
    """
    The project the hook ran in.
    """

    hook: GitHook
    """
    The hook that ran.
    """

    @classmethod
    def install_recorder(
        cls, *, repository: ScratchRepository, hook: GitHook
    ) -> RecordedHookStart:
        """
        :param repository: The project to give the recording hook.
        :param hook: The hook git runs it as.
        :return: The start it will record.
        """
        repository.install_git_hook(
            hook=hook, script=DatasetLocation.ENVIRONMENT_RECORDING_HOOK
        )
        return cls(repository=repository, hook=hook)

    @property
    def variables_file(self) -> Path:
        """
        :return: The commands setting the variables the hook had, missing until it ran.
        """
        hooks = self.repository.run_git(
            GitSubcommand.REVISION_PARSE, GitOption.GIT_PATH, "hooks"
        ).stdout
        return self.repository.project_root / hooks.strip() / f"{self.hook}.environment"

    def run_afterwards(self, *command: str) -> subprocess.CompletedProcess[str]:
        """
        Run what the hook left running, once git has ended: with the hook's variables,
        but none that names a checkout, since the push's own is gone.

        :param command: The command, which works in the project.
        :return: The finished process.
        """
        forgotten = " ".join(GitCheckoutVariable)
        return subprocess.run(
            Bash.locate(environment=os.environ).command(
                *("-c", f'source "$1" && unset {forgotten} && shift && "$@"', "bash"),
                *(self.variables_file.as_posix(), *command),
            ),
            cwd=self.repository.project_root,
            capture_output=True,
            encoding="utf-8",
            env=self.repository.runner_environment(),
        )
