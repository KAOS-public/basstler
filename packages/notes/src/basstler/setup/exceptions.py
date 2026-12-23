"""
The reasons the personal-notes setup stops before it finishes.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, PersonalNotesSetupExitCode
from basstler.github.repository import Repository

if TYPE_CHECKING:
    from basstler.setup.report import CheckResult, SetupCheckName


@dataclass(kw_only=True)
class ForeignNotesRemoteError(CommandFailure, DataclassException, PermissionError):
    """
    Raised when GitHub says the notes remote belongs to somebody other than the caller,
    who may not push to it or finds no notes branch there to share.
    """

    @classproperty
    def exit_code(cls) -> PersonalNotesSetupExitCode:
        """:return: The status this kind of error ends a command with."""
        return PersonalNotesSetupExitCode.FOREIGN_NOTES_REMOTE

    repository: Repository
    """
    The repository the notes remote names.
    """

    login: str
    """
    The account the available credential belongs to.
    """

    def error_message(self) -> str:
        return (
            f"refusing to set up personal notes on '{self.repository.full_name}': it "
            f"is owned by '{self.repository.owner}', but the credential belongs to "
            f"'{self.login}'"
        )

    def suggest_correction(self) -> str:
        return (
            "pass --remote naming your own fork, or a repository you may push to whose "
            "owner has set up its notes branch"
        )


@dataclass(kw_only=True)
class HookScriptFailedError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when a hook script a setup step runs exits with a failure.
    """

    @classproperty
    def exit_code(cls) -> PersonalNotesSetupExitCode:
        """:return: The status this kind of error ends a command with."""
        return PersonalNotesSetupExitCode.HOOK_SCRIPT_FAILED

    script: Path
    """
    The script that failed.
    """

    status: int
    """
    The status it exited with.
    """

    def error_message(self) -> str:
        return f"{self.script.name} exited with status {self.status}"

    def suggest_correction(self) -> str:
        return "its own output above says why; fix that and run the setup again"


@dataclass(kw_only=True)
class NotesUnreadableError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when the setup cannot tell what the notes remote holds, so neither whether to
    create the notes nor that they are there.
    """

    @classproperty
    def exit_code(cls) -> PersonalNotesSetupExitCode:
        """:return: The status this kind of error ends a command with."""
        return PersonalNotesSetupExitCode.NOTES_UNREADABLE

    unread: Mapping[SetupCheckName, CheckResult]
    """
    What the check of each part of the notes that could not be read says.
    """

    def error_message(self) -> str:
        reasons = "".join(
            f"\n  {check_name}: {result.detail}"
            for check_name, result in self.unread.items()
        )
        return f"could not read the notes, so nothing was set up:{reasons}"

    def suggest_correction(self) -> str:
        return "set right what the lines above name, then run the setup again"


@dataclass(kw_only=True)
class CheckSetupFailedError(CommandFailure, DataclassException, RuntimeError):
    """
    Raised when a check-setup.sh run exits with a status that carries no report, or its
    report lacks a requested check or holds a row this package cannot read.
    """

    @classproperty
    def exit_code(cls) -> PersonalNotesSetupExitCode:
        """:return: The status this kind of error ends a command with."""
        return PersonalNotesSetupExitCode.CHECK_SETUP_FAILED

    status: int
    """
    The status check-setup.sh exited with.
    """

    standard_error: str
    """
    What check-setup.sh printed to its standard error.
    """
    missing_checks: list[SetupCheckName]
    """
    The requested checks the report has no row for.
    """

    unreadable_rows: list[str]
    """
    The rows naming a check or a status this package does not declare, or not holding a
    check, a status and a detail.
    """

    def error_message(self) -> str:
        problems = [f"check-setup.sh exited with status {self.status}"]
        if self.missing_checks:
            problems.append(f"reported no row for {', '.join(self.missing_checks)}")
        if self.unreadable_rows:
            problems.append(
                f"printed rows this package cannot read: {self.unreadable_rows}"
            )
        return f"{'; '.join(problems)}\nIts standard error:\n{self.standard_error}"

    def suggest_correction(self) -> str:
        return "fix what its standard error names, then run the setup again"


@dataclass(kw_only=True)
class UnknownSkillError(CommandFailure, DataclassException, LookupError):
    """
    Raised when the setup gate is asked for a skill it does not gate.
    """

    @classproperty
    def exit_code(cls) -> PersonalNotesSetupExitCode:
        """:return: The status this kind of error ends a command with."""
        return PersonalNotesSetupExitCode.USAGE

    skill_name: str
    """
    The name asked for.
    """
    gated_skill_names: list[str]
    """
    The names of the skills the gate knows.
    """

    def error_message(self) -> str:
        return f"no gated skill is named '{self.skill_name}'"

    def suggest_correction(self) -> str:
        return f"name one of: {', '.join(self.gated_skill_names)}"


@dataclass(kw_only=True)
class UnusableStackConfigurationError(DataclassException, ValueError):
    """
    Raised when a ``stack.toml`` cannot be read as text, is no TOML, or names an
    upstream that is no repository.
    """

    path: PurePath
    """
    The file, from the root of the project or of the notes branch.
    """

    reason: str
    """
    What is wrong with it.
    """

    def error_message(self) -> str:
        return f"{self.path.as_posix()} cannot be used: {self.reason}"

    def suggest_correction(self) -> str:
        return "correct the file, then run the check again"
