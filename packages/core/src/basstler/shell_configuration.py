"""
Calls into the plugin's shell configuration, ``resolve-personal-notes-config.sh``, which
decides where the personal-notes remote and branch are.
"""

from __future__ import annotations

import dataclasses
import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, StrEnum
from pathlib import Path, PurePath, PurePosixPath

from basstler.bash import Bash, LocatedProgram
from basstler.environment import GitCheckoutVariable
from basstler.git_vocabulary.configuration import NamedConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.locations import (
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.plugin_root import PluginRoot
from basstler.repository_address import RepositoryAddress
from basstler.text_file import TextFile


class FetchedBranchReference(StrEnum):
    """
    Where the shell configuration keeps a branch it fetched, so a later fetch of
    anything else never moves it the way it moves ``FETCH_HEAD``.
    """

    PERSONAL_NOTES = "refs/basstler/personal-notes"
    """
    The personal-notes branch, as
    :attr:`ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH` last fetched it; the
    shell configuration's ``PERSONAL_NOTES_REFERENCE``.
    """

    NOTES_REPOSITORY_POINTER = "refs/basstler/notes-repository-pointer"
    """
    Origin's notes branch, as session start last fetched it to read the pointer to the
    notes' own repository; the shell configuration's
    ``NOTES_REPOSITORY_POINTER_REFERENCE``.
    """

    def file_at(self, *, path: str | PurePath) -> str:
        """
        :param path: A file's path relative to the branch's root.
        :return: The git object name of that file on the fetched branch, its path
            ``/``-separated on every platform.
        """
        return f"{self}:{PurePosixPath(path)}"


class NotesSourceReference(StrEnum):
    """
    Where a fetch of the notes branch keeps, beside
    :attr:`FetchedBranchReference.PERSONAL_NOTES`, the commit a remote served: the
    remote whose reference is at the same commit is the one the notes came from.
    """

    CONFIGURED_REMOTE = "refs/basstler/personal-notes-source/configured"
    """
    What the configured remote last served; the shell configuration's
    ``CONFIGURED_NOTES_SOURCE``.
    """

    UPSTREAM_REMOTES = "refs/basstler/personal-notes-source/upstream"
    """
    The directory of one reference per upstream remote fallen back to, by its name; the
    shell configuration's ``UPSTREAM_NOTES_SOURCES``.
    """

    ADDRESSES = "refs/basstler/personal-notes-source/address"
    """
    The directory of one reference per address the package fetched the notes from, which
    names that address by a digest. The shell configuration writes none.
    """


class ShellConfigurationFunction(StrEnum):
    """
    The functions of the shell configuration, named once here for every caller.
    """

    FETCH_PERSONAL_NOTES_BRANCH = "fetch_personal_notes_branch"
    """
    Fetches the personal-notes branch into
    :attr:`FetchedBranchReference.PERSONAL_NOTES`.

    Falls back to the current branch's upstream remote when the configured one does not
    carry the branch.
    """

    PLAN_ID_FOR_BRANCH = "plan_id_for_branch"
    """
    Prints the id of the plan that tracks the branch it is given, read from the fetched
    personal-notes branch, and nothing when no plan tracks it.
    """

    RECORDED_GIT_IDENTITY = "recorded_git_identity"
    """
    Prints the commit identity the personal-notes branch records, as its name and email
    separated by a tab.
    """

    RECORD_BASSTLER_PROJECT = "record_basstler_project"
    """
    Records, in the package's environment, the project directory it belongs to.
    """

    REPOSITORY_NAME = "repository_name"
    """
    Prints the project's ``origin`` as ``owner/repo``.
    """

    PLAN_SITE_PAGE_URL = "plan_site_page_url"
    """
    Prints the address of the project's page on the plan site, of one of its plans, or
    of one item's card, and fails when the fetched hub file names no site or the lookup
    fails, the lookup's error going to stderr.
    """

    BASSTLER_PACKAGE_SOURCE = "basstler_package_source"
    """
    Prints what the package is installed from: the checkout the plugin sits in, else its
    repository at the plugin's own release.
    """

    BASSTLER_INSTALL_COMMAND = "basstler_install_command"
    """
    Sets the command installing the package into its environment, from the checkout or
    the plugin's release.
    """

    PRINT_BASSTLER_INSTALL_COMMAND = "print_basstler_install_command"
    """
    Prints on one line the command :attr:`BASSTLER_INSTALL_COMMAND` sets.
    """

    PACKAGE_DEPENDENCIES_REPORT = "package_dependencies_report"
    """
    Prints whether the package's requirements are installed, as the status and the detail
    of a row of the setup report.
    """

    BASSTLER_BRANCH_OR_TAG = "basstler_branch_or_tag"
    """
    Prints the basstler branch or tag the package is installed at outside a checkout:
    the plugin's own release, else ``main``.
    """

    RECORD_COMPLETE_PACKAGE = "record_complete_package"
    """
    Records that the package's environment holds everything declared when
    :attr:`PACKAGE_DECLARATIONS_DIGEST` printed its argument.
    """

    PACKAGE_DECLARATIONS_DIGEST = "package_declarations_digest"
    """
    Prints a checksum of what the checkout's distributions declare.
    """

    PLUGIN_CONTENT_DIGEST = "plugin_content_digest"
    """
    Prints a checksum of the plugin's hooks, skills and manifest, which changes whenever
    the plugin is synced at another commit.
    """

    ENSURE_BASSTLER_PACKAGE = "ensure_basstler_package"
    """
    Installs what the package's environment is missing, also after an install failed.
    """

    ACQUIRE_INSTALL_LOCK = "acquire_basstler_install_lock"
    """
    Takes the install lock, or fails saying why in a variable.
    """

    INSTALL_PACKAGE_AFTER = "install_basstler_package_after"
    """
    Installs what the package's environment is missing once a process has ended.
    """

    READY_BASSTLER_PYTHON = "ready_basstler_python"
    """
    Returns once the package is installed and current for the plugin running it,
    installing it first where it is not, and exits the caller when it still cannot run.
    """

    INSTALLER_ERROR = "installer_error"
    """
    Prints on one line the error in what git or uv printed, given as its argument.
    """

    TEXT_WITHOUT_CREDENTIALS = "text_without_credentials"
    """
    Prints its standard input with no URL's user name or password.
    """

    def run(
        self, *arguments: str, project_root: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """
        Source the shell configuration and call this function.

        :param project_root: The repository to run within; the current directory if not
            given.
        :param arguments: The arguments to call the function with.
        :return: The completed process, with output captured as text.
        """
        configuration = PluginRoot.locate(environment=os.environ).path_of(
            location=PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT
        )
        return subprocess.run(
            Bash.locate(environment=os.environ).command(
                "-c",
                f'source "{configuration}" && {self} "$@"',
                PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
                *arguments,
            ),
            cwd=project_root,
            capture_output=True,
            encoding="utf-8",
        )


# %% reading a value out of the clone


def git_value(project_root: Path, *arguments: str) -> str | None:
    """
    Read a value git can answer for a clone, or nothing when it has no answer.

    An absent answer is an ordinary outcome here - an unset configuration key, a remote
    the clone never added - so it is reported rather than raised, and every caller in
    this module falls through to the next thing it knows.

    :param project_root: The clone to run in.
    :param arguments: The git subcommand and its arguments.
    :return: The trimmed output, bytes that are no UTF-8 kept as surrogates, or ``None``
        when the command failed or said nothing.
    """
    completed = subprocess.run(
        [LocatedProgram.GIT, *arguments],
        cwd=project_root,
        env=GitCheckoutVariable.environment_in(working_directory=project_root),
        capture_output=True,
        encoding="utf-8",
        errors="surrogateescape",
    )
    if completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


# %% the settings whose values the printed steps depend on


class PersonalNotesSettingSource(StrEnum):
    """
    What a personal-notes setting's value was read from, in the order they are asked.
    """

    GIT_CONFIGURATION = "git config"
    """
    The setting's git config key.
    """

    ENVIRONMENT_VARIABLE = "environment variable"
    """
    The setting's environment variable.
    """

    RECORDED_POINTER = "pointer"
    """
    The pointer origin's notes branch holds, as session start recorded it.
    """

    DEFAULT = "built-in default"
    """
    Nothing: no source names a value.
    """


@dataclass(frozen=True, kw_only=True)
class ResolvedPersonalNotesSetting:
    """
    The value a personal-notes setting has in one clone, and where it comes from.
    """

    value: str
    """
    The value in force.
    """

    source: PersonalNotesSettingSource
    """
    What named it.
    """


@dataclass(frozen=True)
class PersonalNotesSettingSpecification:
    """
    Where one personal-notes setting is read from, and what it falls back to.

    resolve-personal-notes-config.sh is the definition of both the precedence and the
    defaults; this mirrors them because the shell file exports nothing a child process
    could read them from.
    """

    git_config_key: str
    """
    The git config key that takes precedence over everything else.
    """

    environment_variable: str
    """
    The environment variable read when no git config value is set.
    """

    default: str
    """
    The value in force when none of the sources above and below is set.
    """

    pointer_record: RepositoryStateLocation | None = None
    """
    Where session start records the value origin's notes branch points to, read when
    neither the git config key nor the variable is set; ``None`` for a setting no
    pointer names.
    """

    def resolve(self, *, project_root: Path, environment: Mapping[str, str]) -> str:
        """
        Read this setting's value as the hooks themselves would.

        :param project_root: The clone whose git config to read.
        :param environment: The environment to read the variable from.
        :return: The value in force.
        """
        return self.resolve_with_source(
            project_root=project_root, environment=environment
        ).value

    def resolve_with_source(
        self, *, project_root: Path, environment: Mapping[str, str]
    ) -> ResolvedPersonalNotesSetting:
        """
        :param project_root: The clone whose git config to read.
        :param environment: The environment to read the variable from.
        :return: The value in force, and what named it.
        """
        configured = git_value(
            project_root,
            GitSubcommand.CONFIGURATION,
            GitOption.GET,
            self.git_config_key,
        )
        if configured is not None:
            return ResolvedPersonalNotesSetting(
                value=configured, source=PersonalNotesSettingSource.GIT_CONFIGURATION
            )
        variable = environment.get(self.environment_variable)
        if variable:
            return ResolvedPersonalNotesSetting(
                value=variable, source=PersonalNotesSettingSource.ENVIRONMENT_VARIABLE
            )
        pointed_to = self.recorded_pointer_value(project_root=project_root)
        if pointed_to is not None:
            return ResolvedPersonalNotesSetting(
                value=pointed_to, source=PersonalNotesSettingSource.RECORDED_POINTER
            )
        return ResolvedPersonalNotesSetting(
            value=self.default, source=PersonalNotesSettingSource.DEFAULT
        )

    def recorded_pointer_value(self, *, project_root: Path) -> str | None:
        """
        :param project_root: The clone session start followed the pointer in.
        :return: The value session start last recorded from the pointer, or ``None``
            when it recorded none that names a repository.
        """
        record = self.pointer_record_file(project_root=project_root)
        if record is None or not record.is_file():
            return None
        recorded = TextFile(path=record).read().rstrip("\n")
        configured_url = git_value(
            project_root,
            GitSubcommand.CONFIGURATION,
            GitOption.GET,
            NamedConfigurationKey.REMOTE_URL.key(name=recorded),
        )
        is_followed = RepositoryAddress(text=recorded).can_be_pointed_to(
            configured_url=configured_url
        )
        return recorded if is_followed else None

    def pointer_record_file(self, *, project_root: Path) -> Path | None:
        """
        :param project_root: The clone session start follows the pointer in.
        :return: The file :attr:`pointer_record` is in that clone, ``None`` for a
            setting no pointer names and outside a repository.
        """
        if self.pointer_record is None:
            return None
        common_directory = git_value(
            project_root, GitSubcommand.REVISION_PARSE, GitOption.COMMON_GIT_DIRECTORY
        )
        if common_directory is None:
            return None
        return Path(project_root, common_directory) / self.pointer_record


class PersonalNotesSetting(PersonalNotesSettingSpecification, Enum):
    """
    The three settings that decide where personal notes live, in the order the printed
    variable list uses them, each member being its own specification.

    .. note::
       Both :meth:`__new__` and :meth:`__init__` are needed: the enum machinery builds a
       member's value by calling the mixed-in type with the member's value as arguments,
       which a specification with no defaulted field cannot survive.
    """

    def __new__(
        cls, specification: PersonalNotesSettingSpecification
    ) -> PersonalNotesSetting:
        """
        Make the member without letting the enum rebuild the specification from it.

        :param specification: Where this setting is read from.
        :return: The member, carrying that specification as its value.
        """
        member = object.__new__(cls)
        member._value_ = specification
        return member

    def __init__(self, specification: PersonalNotesSettingSpecification) -> None:
        """
        Carry the specification's values on the member itself.

        :param specification: Where this setting is read from.
        """
        for field in dataclasses.fields(PersonalNotesSettingSpecification):
            object.__setattr__(self, field.name, getattr(specification, field.name))

    REMOTE = PersonalNotesSettingSpecification(
        git_config_key="claude.personalNotesRemote",
        environment_variable="CLAUDE_PERSONAL_NOTES_REMOTE",
        default="origin",
        pointer_record=RepositoryStateLocation.NOTES_REPOSITORY_RECORD,
    )
    """
    The remote, or raw URL, the notes branch lives on.
    """
    BRANCH = PersonalNotesSettingSpecification(
        git_config_key="claude.personalNotesBranch",
        environment_variable="CLAUDE_PERSONAL_NOTES_BRANCH",
        default="claude/personal-notes",
    )
    """
    The branch the notes are stored on.
    """
    PATH = PersonalNotesSettingSpecification(
        git_config_key="claude.personalNotesPath",
        environment_variable="CLAUDE_PERSONAL_NOTES_PATH",
        default=ProjectLocation.PERSONAL_NOTES_DOCUMENT.as_posix(),
    )
    """
    Where on that branch the notes file sits.
    """
