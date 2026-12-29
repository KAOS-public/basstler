"""
Running one of the things this repository ships, the way a caller runs it: from a
project root, both streams captured, with the variables the run must not inherit
removed.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from basstler.bash import Bash, LocatedProgram
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import PluginLocation

from basstler_testing.constants.paths import RepositoryLocation


@dataclass(frozen=True, kw_only=True)
class ScriptRunner(ABC):
    """
    Runs something from a project root and hands back the finished process.

    The process is returned rather than asserted on, because an exit status and a stderr
    are usually what a test is about.
    """

    project_root: Path
    """
    The directory to run in, standing for the checkout a real caller runs from.
    """

    removed_variable_prefixes: tuple[str, ...] = ()
    """
    Variables the run must not inherit, removed by the prefix of their name, a whole
    name being its own prefix.
    """

    set_variables: Mapping[str, str] = field(default_factory=dict)
    """
    Variables every run of this runner sets, ahead of what a single call sets.
    """

    standard_input: str | None = None
    """
    What every run reads on standard input, this process's own when ``None``.
    """

    @property
    @abstractmethod
    def command(self) -> tuple[str, ...]:
        """:return: What to run, before the arguments of any particular call."""

    def environment(self, *, overrides: Mapping[str, str]) -> dict[str, str]:
        """
        :param overrides: Variables this call sets.
        :return: This process's own environment, minus what
            :attr:`removed_variable_prefixes` names, plus :attr:`set_variables`, plus the
            overrides.
        """
        inherited = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith(self.removed_variable_prefixes)
        }
        return {**inherited, **self.set_variables, **overrides}

    def run(
        self, *arguments: str, **environment_overrides: str
    ) -> subprocess.CompletedProcess[str]:
        """
        :param arguments: The arguments this call passes.
        :param environment_overrides: Variables to set for this run, for the tests that
            exercise resolution from the environment.
        :return: The finished subprocess, with both streams captured as text.
        """
        return subprocess.run(
            [*self.command, *arguments],
            cwd=self.project_root,
            input=self.standard_input,
            capture_output=True,
            encoding="utf-8",
            env=self.environment(overrides=environment_overrides),
        )


@dataclass(frozen=True, kw_only=True)
class PythonModuleRunner(ScriptRunner):
    """
    Runs a module of this repository's package as ``python3 -m``.

    By module rather than by path, which is how every shell entry point invokes them: an
    interpreter given a file path puts that file's own directory on ``sys.path`` in
    place of the project root, so the module's imports of its siblings stop resolving.
    """

    module_name: str
    """
    The dotted import path, e.g. ``"basstler.stack"`` - read off the imported module
    rather than spelled out, so a rename cannot leave this behind.
    """

    @property
    def command(self) -> tuple[str, ...]:
        """:return: This interpreter, running that module."""
        return (sys.executable, "-m", self.module_name)


@dataclass(frozen=True, kw_only=True)
class BashScriptRunner(ScriptRunner):
    """
    Runs one of the bash entry points that stay under ``.claude/``.
    """

    script_path: Path
    """
    The script to run, usually the scratch layout's own copy rather than the
    repository's.
    """

    @property
    def command(self) -> tuple[str, ...]:
        """:return: bash, running that script."""
        return tuple(Bash.locate(environment=os.environ).command(str(self.script_path)))


@dataclass(frozen=True, kw_only=True)
class BashCommandRunner(ScriptRunner):
    """
    Runs a script given as text, such as a workflow step's ``run``, as Actions runs one.
    """

    script: str
    """
    The script to run.
    """

    @property
    def command(self) -> tuple[str, ...]:
        """:return: bash, exiting at the script's first failing command."""
        return tuple(
            Bash.locate(environment=os.environ).command("-e", "-c", self.script)
        )


@contextmanager
def empty_repository() -> Iterator[Path]:
    """
    Make a git repository holding nothing, for a run whose result depends on no project.

    :return: Its root, removed afterwards.
    """
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(
            [LocatedProgram.GIT, GitSubcommand.INITIALIZE, GitOption.QUIET, directory],
            check=True,
        )
        yield Path(directory)


def configuration_value(variable_name: str) -> str:
    """
    :param variable_name: A variable the shell configuration assigns.
    :return: Its value once this repository's plugin's shell configuration is sourced
        from an empty repository.
    """
    with empty_repository() as project_root:
        return subprocess.run(
            Bash.locate(environment=os.environ).command(
                "-c",
                'source "$0" && printf "%s" "${!1}"',
                RepositoryLocation.HOOKS
                / PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.value.name,
                variable_name,
            ),
            cwd=project_root,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout
