"""
The base of the setup checks, and those that read only this computer.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.locations import ReleaseRepositoryLocation
from basstler.locations import PluginLocation, ProjectLocation
from basstler.playbook.component import PlaybookComponent
from basstler.setup.basstler_home import BasstlerHome
from basstler.setup.dependencies import RequirementSource
from basstler.setup.feature_tips import FeatureTipsSetup
from basstler.setup.locations import BasstlerHomeFile, SetupPluginSkillLocation
from basstler.setup.report import (
    CheckResult,
    CheckStatus,
    InspectedClone,
    SetupCheckName,
)
from basstler.shell_configuration import ShellConfigurationFunction
from basstler.text_file import TextFile

NOT_IGNORED_STATUS = 1
"""
What ``git check-ignore`` exits with where it ignores none of the files it is given.
"""

# %% the base


@dataclass(frozen=True, kw_only=True)
class SetupCheck(PlaybookComponent, ABC):
    """
    One thing a set up clone has.
    """

    @classproperty
    @abstractmethod
    def check_name(cls) -> SetupCheckName:
        """
        The name the check is reported under.
        """

    @classproperty
    def status_when_unreadable(cls) -> CheckStatus:
        """
        What the check reports where reading what it checks raises.
        """
        return CheckStatus.UNVERIFIED

    @abstractmethod
    def result(self, *, clone: InspectedClone) -> CheckResult:
        """
        :param clone: The clone to check.
        :return: What the check finds.
        """


# %% the plugin


@dataclass(frozen=True, kw_only=True)
class ToolingFilesCheck(SetupCheck):
    """
    The plugin's own files the setup relies on are there.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.TOOLING_FILES

    def result(self, *, clone: InspectedClone) -> CheckResult:
        plugin_directory = clone.plugin_root.directory
        missing = [
            path.as_posix()
            for path in (
                plugin_directory
                / ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin,
                plugin_directory / SetupPluginSkillLocation.PLAN_SCHEMA,
            )
            if not path.is_file()
        ]
        if missing:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"the basstler plugin at {plugin_directory.as_posix()} is "
                f"missing: {' '.join(missing)} - reinstall the plugin",
            )
        return CheckResult(
            status=CheckStatus.OK,
            detail="the plugin's manifest and the schema reference are both present",
        )


@dataclass(frozen=True, kw_only=True)
class SessionStartHookCheck(SetupCheck):
    """
    The plugin registers the hook that writes ``CLAUDE.local.md``.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.SESSION_START_HOOK

    def result(self, *, clone: InspectedClone) -> CheckResult:
        registrations = clone.plugin_root.path_of(
            location=PluginLocation.HOOK_REGISTRATIONS
        )
        script_name = PluginLocation.SESSION_START_SCRIPT.name
        if (
            not registrations.is_file()
            or script_name not in TextFile(path=registrations).read()
        ):
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"{registrations.as_posix()} does not register {script_name} - "
                f"{ProjectLocation.LOCAL_INSTRUCTIONS.as_posix()} will never be "
                "populated",
            )
        return CheckResult(
            status=CheckStatus.OK,
            detail="registered in the plugin's "
            f"{PluginLocation.HOOK_REGISTRATIONS.as_posix()}",
        )


# %% the session's instructions


@dataclass(frozen=True, kw_only=True)
class IgnoredLocalInstructionsCheck(SetupCheck):
    """
    Git ignores ``CLAUDE.local.md``.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.CLAUDE_LOCAL_MD_IGNORED

    def result(self, *, clone: InspectedClone) -> CheckResult:
        file_name = ProjectLocation.LOCAL_INSTRUCTIONS.as_posix()
        search = GitCommandRunner(working_directory=clone.project_root).attempt(
            GitSubcommand.CHECK_IGNORE, file_name
        )
        if search.exit_status == NOT_IGNORED_STATUS:
            return CheckResult(
                status=CheckStatus.NEEDS_SETUP,
                detail=f"{file_name} is not gitignored here - personal notes could end "
                "up in a commit",
            )
        search.raise_if_failed()
        return CheckResult(
            status=CheckStatus.OK,
            detail=f"{file_name} is gitignored, so notes can never be committed",
        )


@dataclass(frozen=True, kw_only=True)
class WrittenLocalInstructionsCheck(SetupCheck):
    """
    A session start wrote ``CLAUDE.local.md``.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.CLAUDE_LOCAL_MD

    def result(self, *, clone: InspectedClone) -> CheckResult:
        written = clone.project_root / ProjectLocation.LOCAL_INSTRUCTIONS
        if written.is_file():
            return CheckResult(
                status=CheckStatus.OK, detail=f"populated at {written.as_posix()}"
            )
        return CheckResult(
            status=CheckStatus.NEEDS_SETUP,
            detail=f"not written yet - run ./{PluginLocation.SESSION_START_SCRIPT.name} "
            "once the checks above pass, or start a fresh session",
        )


# %% the package and Claude Code


@dataclass(frozen=True, kw_only=True)
class PackageDependenciesCheck(SetupCheck):
    """
    Everything the package requires is installed for the interpreter running it.

    While any install is locked, or a requirement is missing, the shell configuration
    answers: it knows whose install is still running and how to run one.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.PACKAGE_DEPENDENCIES

    def result(self, *, clone: InspectedClone) -> CheckResult:
        install_locks = (
            BasstlerHome.from_current_user().directory / BasstlerHomeFile.INSTALL_LOCKS
        )
        if (
            any(install_locks.glob("*"))
            or RequirementSource.from_this_package().missing()
        ):
            report = ShellConfigurationFunction.PACKAGE_DEPENDENCIES_REPORT.run(
                project_root=clone.project_root
            )
            report.check_returncode()
            return CheckResult.from_fields(fields=report.stdout.strip())
        return CheckResult(
            status=CheckStatus.OK,
            detail="the basstler package and every requirement it declares are "
            f"installed for {Path(sys.executable).as_posix()}",
        )


@dataclass(frozen=True, kw_only=True)
class FeatureTipsCheck(SetupCheck):
    """
    Claude Code shows new features' hints, which is optional, so never needed setup.
    """

    @classproperty
    def check_name(cls) -> SetupCheckName:
        return SetupCheckName.FEATURE_TIPS

    @classproperty
    def status_when_unreadable(cls) -> CheckStatus:
        """
        :attr:`SetupCheck.status_when_unreadable`, of hints nobody needs.
        """
        return CheckStatus.INFORMATIONAL

    def result(self, *, clone: InspectedClone) -> CheckResult:
        return FeatureTipsSetup.from_current_user().status()
