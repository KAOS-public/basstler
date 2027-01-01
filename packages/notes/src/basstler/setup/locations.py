"""
The files and directories the personal-notes setup names.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from basstler.environment import UserDirectoryVariable
from basstler.locations import (
    INSTALLED_PACKAGE,
    PathEnumeration,
    PluginFile,
    PluginLocation,
    PluginSkillLocation,
)


class SetupPluginLocation(PluginFile):
    """
    The plugin's scripts the setup runs or names, relative to the plugin's root.
    """

    SETUP_CHECK_SCRIPT = PluginLocation.HOOKS / "check-setup.sh"
    """
    Reports, one row per prerequisite, what the personal-notes setup still lacks.
    """

    GIT_IDENTITY_SAVING_SCRIPT = PluginLocation.HOOKS / "save-git-identity.sh"
    """
    Saves the user's git identity to the personal-notes branch.
    """


class SetupPluginSkillLocation(PluginFile):
    """
    The files of the plugin's skills the setup reads, relative to the plugin's root.
    """

    STARTER_NOTES = (
        PluginSkillLocation.SKILLS / "setup-personal-notes" / "starter-notes.md"
    )
    """
    The conventions a new personal-notes file can be seeded with.
    """

    PLAN_SCHEMA = PluginSkillLocation.SKILLS / "plan-create" / "plan-schema.md"
    """
    The reference of a plan's schema, which the planning skills follow.
    """


class SetupUserDataLocation(PathEnumeration):
    """
    The files the setup keeps in the user's data directory, relative to it.
    """

    FEATURE_TIPS = Path("basstler") / "feature-tips.json"
    """
    The new features' hints, in the form Claude Code reads extra spinner tips from.
    """

    def under_data_directory(self, *, environment: Mapping[str, str]) -> Path:
        """
        :param environment: The environment that may name the user's data directory.
        :return: The file's path in that directory.
        """
        return UserDirectoryVariable.DATA_HOME.directory(environment=environment) / self


class BasstlerHomeFile(PathEnumeration):
    """
    basstler's home directory, and what the setup records in it.
    """

    HOME_UNDER_DATA = Path("basstler")
    """
    The home directory, relative to the user's data directory, where no variable names
    it.
    """

    INSTALL_LOCKS = Path("install-locks")
    """
    The directory holding one lock for each environment being created or installed into,
    under the environment's own name.
    """

    ENVIRONMENTS = Path("environments")
    """
    The directory holding one package environment for each project.
    """

    SESSION_PLUGIN = Path("session-plugin.json")
    """
    The release and source of the plugin the last session started with.
    """


class PackageEnvironmentFile(PathEnumeration):
    """
    What the shell configuration records about a package environment.
    """

    PROJECT_RECORD = Path("basstler-project")
    """
    The project directory the environment belongs to, relative to the environment.
    """

    LOCK_HOLDER = Path("pid")
    """
    The id of the process holding an install lock, relative to the lock.
    """


class SetupScript(PathEnumeration):
    """
    The bash scripts the setup runs.
    """

    HOLD_INSTALL_LOCK = INSTALLED_PACKAGE.shipped(
        path=Path("setup") / "hold_install_lock.sh"
    )
    """
    Holds an install lock for as long as it runs.
    """
