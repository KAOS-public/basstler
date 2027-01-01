"""
The throwaway git repository the hook integration tests run against: a project root, a
bare repository standing in for the notes remote, and a scratch basstler checkout
holding the plugin under test.
"""

from __future__ import annotations

import pytest

import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, StrEnum
from importlib.metadata import distributions
from pathlib import Path, PurePosixPath
from types import ModuleType

from basstler.directory_tree import DirectoryTree
from basstler.environment import UserDirectoryVariable
from basstler.bash import Bash, LocatedProgram
from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git_configuration import (
    GitConfigurationKey,
    NamedConfigurationKey,
)
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import ProjectLocation, PackageLocation, PluginLocation
from basstler.package_map import Distribution
from basstler.shell_configuration import (
    FetchedBranchReference,
    PersonalNotesSetting,
    ShellConfigurationFunction,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import (
    ConfigurationVariable,
    FileMode,
    ScrubbedEnvironmentPrefix,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import (
    DatasetLocation,
    RepositoryLocation,
    SkillDirectory,
)
from basstler_testing.constants.stack import RemoteName
from basstler_testing.exceptions import IncompleteSuiteEnvironmentError
from basstler_testing.plugin_manifest import PluginManifest, PluginManifestKey
from basstler_testing.script_runner import BashScriptRunner


class PackageSourceFile(StrEnum):
    """
    The parts of a basstler checkout that make it one, relative to its root.
    """

    METADATA = "pyproject.toml"
    """
    The workspace's metadata, and each distribution's.
    """

    LOCK = "uv.lock"
    """
    The versions the workspace installs at.
    """

    README = "README.md"
    """
    The repository's readme.
    """

    PACKAGES = "packages"
    """
    The directory holding a directory for each distribution.
    """

    SOURCE = "src"
    """
    The directory of a distribution holding its part of the package.
    """


def install_hook_scripts_into(plugin_root: Path, *script_names: str) -> None:
    """
    Copy the real hook scripts under test into a plugin.

    :param plugin_root: The plugin to copy them into.
    :param script_names: File names within the hooks directory.
    """
    hooks_directory = plugin_root / PluginLocation.HOOKS.value.name
    hooks_directory.mkdir(parents=True, exist_ok=True)
    for script_name in script_names:
        shutil.copy(
            RepositoryLocation.HOOKS / script_name, hooks_directory / script_name
        )


def install_package_into(checkout_root: Path) -> None:
    """
    Copy the real :mod:`basstler` package and its metadata into a checkout, so a plugin in
    that checkout runs ``python3 -m basstler.<module>`` from the checkout's own source,
    the way a plugin run from a clone of its repository does.

    Build output and the board snapshot are left behind, as a fresh clone has neither.

    :param checkout_root: The checkout to copy it into.
    """
    checkout_root.mkdir(parents=True, exist_ok=True)
    for file in (
        PackageSourceFile.METADATA,
        PackageSourceFile.LOCK,
        PackageSourceFile.README,
    ):
        shutil.copy(RepositoryLocation.ROOT / file, checkout_root / file)
    for distribution in (
        RepositoryLocation.ROOT / PackageSourceFile.PACKAGES
    ).iterdir():
        destination = checkout_root / PackageSourceFile.PACKAGES / distribution.name
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copy(distribution / PackageSourceFile.METADATA, destination)
        shutil.copytree(
            distribution / PackageSourceFile.SOURCE,
            destination / PackageSourceFile.SOURCE,
            ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"),
            dirs_exist_ok=True,
        )


def write_interpreter_wrapper(destination: Path) -> Path:
    """
    Write an executable at *destination* that runs the interpreter running this suite.

    :param destination: Where to write it, its directories created as needed.
    :return: *destination*.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8"
    )
    destination.chmod(FileMode.EXECUTABLE)
    return destination


class GitHook(StrEnum):
    """
    The git hooks a test gives the scratch project, each named as git looks it up.
    """

    PRE_COMMIT = "pre-commit"
    """
    Runs before every commit, and aborts it when it fails.
    """

    POST_CHECKOUT = "post-checkout"
    """
    Runs after every checkout, a new worktree's included, whose command fails with it.
    """

    PRE_PUSH = "pre-push"
    """
    Runs before every push, and aborts it when it fails.
    """


class SetupPrerequisiteFile(StrEnum):
    """
    The files check-setup.sh's ``tooling_files`` check requires, relative to the plugin
    root.
    """

    PLUGIN_MANIFEST = ".claude-plugin/plugin.json"
    """
    The plugin's manifest, which names a version only once the plugin is released.
    """

    PLAN_SCHEMA = (SkillDirectory.PLAN_CREATE / "plan-schema.md").as_posix()
    """
    The manifest field reference.
    """


@dataclass(frozen=True, kw_only=True)
class GitIdentity:
    """
    The name and email a commit is authored with.
    """

    name: str
    """
    The value of ``user.name``.
    """

    email: str
    """
    The value of ``user.email``.
    """

    def to_git_config_file(self) -> str:
        """
        Render this identity in the git-config format the hooks read it back from.

        :return: The file's contents.
        """
        return f"[user]\n\tname = {self.name}\n\temail = {self.email}\n"

    @classmethod
    def from_git_config_file(cls, *, path: Path) -> GitIdentity:
        """
        Read an identity back through git itself, rather than by parsing the file, so a
        test asserts what the hooks will actually resolve from it.

        :param path: The git-config-format file to read.
        :return: The identity it records.
        """
        return cls(
            name=read_git_config_value(path, GitConfigurationKey.USER_NAME),
            email=read_git_config_value(path, GitConfigurationKey.USER_EMAIL),
        )


def read_git_config_value(path: Path, key: str) -> str:
    """
    Read one key out of a git-config-format file.

    :param path: The file to read.
    :param key: The dotted config key, such as ``user.name``.
    :return: The value, stripped of its trailing newline.
    """
    result = subprocess.run(
        [
            LocatedProgram.GIT,
            GitSubcommand.CONFIGURATION,
            GitOption.FILE,
            str(path),
            GitOption.GET,
            key,
        ],
        capture_output=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        pytest.fail(result.stderr)
    return result.stdout.strip()


SCRATCH_IDENTITY = GitIdentity(name="Scratch Repo", email="scratch-repo@example.com")
"""
The repository-local identity every scratch repository is created with.

A CI runner has no ambient git identity configured, so committing in the scratch layout
has to depend on this rather than on the environment already having one.
"""


class IdentitySample(Enum):
    """
    Who a commit to the notes may be made as, none of them :data:`SCRATCH_IDENTITY`.
    """

    COMPUTER = GitIdentity(name="Container User", email="container@example.com")
    """
    Whom the user settings of a cloud container name, which is nobody working there.
    """

    OWNER = GitIdentity(name="Ada O'Lovelace", email="ada@example.com")
    """
    Whom the notes record for their owner, whose name holds a quote.
    """

    COLLEAGUE = GitIdentity(name="Grace Hopper", email="grace@example.com")
    """
    Whom the notes record for a colleague.
    """

    CHOSEN = GitIdentity(name="Chosen Here", email="chosen@example.com")
    """
    Whom the person chose for the clone or the command.
    """


def initialize_bare_repository(path: Path) -> Path:
    """
    Create an empty bare repository, usable as a git remote.

    :param path: Where to create it.
    :return: The same path, for passing to git as a remote.
    """
    subprocess.run(
        [
            LocatedProgram.GIT,
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
            GitOption.BARE,
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    turn_off_maintenance(git_directory=path)
    return path


def turn_off_maintenance(*, git_directory: Path) -> None:
    """
    Keep git from tidying a repository in the background, which goes on after the
    command that started it ends.

    :param git_directory: The repository's git directory, already initialized.
    """
    # Written as text because a git run for each setting is slow on Windows.
    settings = TextFile(path=git_directory / "config")
    settings.write(text=f"{settings.read()}[maintenance]\n\tauto = false\n")


def write_scratch_git_settings(checkout: Path) -> None:
    """
    Give a repository :data:`SCRATCH_IDENTITY`, and turn off what a throwaway repository
    has no use for.

    :param checkout: The repository's working tree, already initialized.
    """
    git_directory = checkout / ".git"
    turn_off_maintenance(git_directory=git_directory)
    # Written as text because a git run for each setting is slow on Windows. Signing would
    # need a reachable signing service.
    settings = TextFile(path=git_directory / "config")
    settings.write(
        text=f"{settings.read()}"
        f"[user]\n\tname = {SCRATCH_IDENTITY.name}\n\temail = {SCRATCH_IDENTITY.email}\n"
        "[commit]\n\tgpgsign = false\n"
    )


@dataclass(kw_only=True)
class ScratchClone:
    """
    A clone a test works in.
    """

    project_root: Path
    """
    The clone's own directory.
    """

    def lock_reference(self, *, reference: str) -> None:
        """
        Hold the lock git takes on a reference while it updates it, as another git
        process doing so at the same moment does, so updating it fails.

        :param reference: The full reference, such as ``refs/heads/main``.
        """
        lock = self.project_root / ".git" / f"{reference}.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=lock).write(text="")


@dataclass(kw_only=True)
class ScratchRepository(ScratchClone):
    """
    A scratch project root, a bare repository standing in for its notes remote, and the
    git operations the hook tests perform on the pair.
    """

    notes_remote_path: Path
    """
    The bare repository the notes branch is pushed to and fetched from.
    """

    work_remote_path: Path | None = None
    """
    The bare repository standing in for the project's own remote, created only by
    :meth:`serve_origin_as`, so a test that names no ``origin`` has none.
    """

    @property
    def checkout_root(self) -> Path:
        """
        The scratch basstler checkout the plugin under test sits in, beside the project.
        """
        return self.project_root.parent / "basstler-checkout"

    @property
    def package_declaration(self) -> Path:
        """
        The scratch checkout's ``basstler`` distribution metadata, which a checkout's
        requirements are read from.
        """
        return self.checkout_root / PackageLocation.META_PACKAGE_METADATA.relative_to(
            PackageLocation.SOURCE_TREE
        )

    def detach_plugin_from_checkout(self) -> None:
        """
        Make the scratch plugin one installed on its own, outside a checkout.
        """
        (self.checkout_root / PackageSourceFile.LOCK).unlink()

    @property
    def plugin_root(self) -> Path:
        """
        The plugin under test, whose hooks are run against the project.
        """
        return self.checkout_root / RepositoryLocation.PLUGIN.value.name

    @property
    def basstler_home(self) -> Path:
        """
        The scratch stand-in for the per-user directory the package's environment lives in.
        """
        return self.project_root.parent / "basstler-home"

    @property
    def user_configuration(self) -> Path:
        """
        The scratch stand-in for the user's configuration directory, where a local site's
        service is installed.
        """
        return self.project_root.parent / "user-configuration"

    @classmethod
    def create(cls, *, parent_directory: Path) -> ScratchRepository:
        """
        Build a scratch repository with git initialized and its notes remote created,
        but nothing committed yet.

        :param parent_directory: Where to put the project root, the plugin and the notes
            remote, typically pytest's per-test temporary directory.
        :return: The new scratch repository.
        """
        project_root = parent_directory / "project"
        project_root.mkdir(parents=True)
        repository = cls(
            project_root=project_root,
            notes_remote_path=initialize_bare_repository(
                parent_directory / "personal-notes.git"
            ),
        )
        repository.run_git(
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
            f"--initial-branch={ScratchBranch.INITIAL}",
        )
        write_scratch_git_settings(project_root)
        return repository

    def clear_local_git_identity(self) -> None:
        """
        Remove the repository-local identity :meth:`create` sets, leaving the clone in
        the state a fresh one is really in.
        """
        self.run_git(
            GitSubcommand.CONFIGURATION, GitOption.UNSET, GitConfigurationKey.USER_NAME
        )
        self.run_git(
            GitSubcommand.CONFIGURATION, GitOption.UNSET, GitConfigurationKey.USER_EMAIL
        )

    def local_git_identity(self) -> GitIdentity | None:
        """
        Read the identity configured in this repository's own config.

        :return: The identity, or ``None`` if either half is unset.
        """
        values = []
        for key in (GitConfigurationKey.USER_NAME, GitConfigurationKey.USER_EMAIL):
            result = self.run_git_allowing_failure(
                GitSubcommand.CONFIGURATION, GitOption.LOCAL, GitOption.GET, key
            )
            if result.returncode != 0:
                return None
            values.append(result.stdout.strip())
        name, email = values
        return GitIdentity(name=name, email=email)

    def leave_identity_to_the_computer(self) -> dict[str, str]:
        """
        Leave the clone as a fresh one in a cloud container is: without an identity of
        its own, on a computer whose user settings name :attr:`IdentitySample.COMPUTER`.

        :return: The variables that put those user settings in force.
        """
        self.clear_local_git_identity()
        user_settings = self.project_root.parent / "user.gitconfig"
        TextFile(path=user_settings).write(
            text=IdentitySample.COMPUTER.value.to_git_config_file()
        )
        return {GitVariable.GLOBAL_CONFIGURATION: user_settings.as_posix()}

    def keep_notes_upstream_only(self, *, origin_url: str, upstream_url: str) -> None:
        """
        Let the current branch track a second remote, ``upstream``, which alone has the
        notes, as a person's own fork of a shared repository does.

        :param origin_url: The URL of ``origin``, the notes remote no setting names.
        :param upstream_url: The URL of ``upstream``.
        """
        self.serve_origin_as(clone_url=origin_url)
        self.run_git(
            GitSubcommand.CONFIGURATION,
            GitOption.UNSET,
            PersonalNotesSetting.REMOTE.git_config_key,
        )
        self.serve_url_from_notes_remote(clone_url=upstream_url)
        name = "upstream"
        self.run_git(GitSubcommand.REMOTE, RemoteAction.ADD, name, upstream_url)
        self.run_git(RemoteSubcommand.PUSH, GitOption.QUIET, name, ScratchBranch.WORK)
        self.run_git(
            *(GitSubcommand.BRANCH, GitOption.QUIET, GitOption.TRACKED_BRANCH),
            f"{name}/{ScratchBranch.WORK}",
        )

    def record_git_identity(
        self, *, identity: GitIdentity, path: PurePosixPath | None = None
    ) -> None:
        """
        Record *identity* on the published notes branch.

        :param identity: The identity.
        :param path: The identity file, the notes' owner's by default.
        """
        self.update_notes_branch_file(
            relative_path=path or ProjectLocation.GIT_IDENTITY,
            content=identity.to_git_config_file(),
        )

    def latest_notes_commit(self) -> tuple[GitIdentity, GitIdentity]:
        """
        :return: The author and the committer of the newest commit of the published
            notes branch.
        """
        name, email, committer_name, committer_email = self.run_git(
            GitSubcommand.LOG,
            GitOption.ONE_COMMIT,
            f"{GitOption.FORMAT}=%an%n%ae%n%cn%n%ce",
            ScratchBranch.PERSONAL_NOTES,
            cwd=self.notes_remote_path,
        ).stdout.splitlines()
        return (
            GitIdentity(name=name, email=email),
            GitIdentity(name=committer_name, email=committer_email),
        )

    @property
    def git(self) -> GitCommandRunner:
        """:return: A runner for git in the project root."""
        return GitCommandRunner(working_directory=self.project_root)

    def run_git(
        self, *arguments: str, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """
        Run git in the project root, failing the test if it reports an error.

        :param arguments: The arguments to pass to git.
        :param cwd: Where to run it, defaulting to the project root.
        :return: The finished subprocess.
        """
        result = self.run_git_allowing_failure(*arguments, cwd=cwd)
        if result.returncode != 0:
            pytest.fail(result.stderr)
        return result

    def add_remote(self, *, name: str, url: str) -> None:
        """
        Add a git remote to the project.

        :param name: What to call the remote.
        :param url: Where it points.
        """
        self.run_git(GitSubcommand.REMOTE, RemoteAction.ADD, name, url)

    def run_git_allowing_failure(
        self, *arguments: str, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """
        Run git in the project root, for the queries whose failure is a valid answer
        rather than a broken test.

        :param arguments: The arguments to pass to git.
        :param cwd: Where to run it, defaulting to the project root.
        :return: The finished subprocess.
        """
        return subprocess.run(
            [LocatedProgram.GIT, *arguments],
            cwd=cwd or self.project_root,
            capture_output=True,
            encoding="utf-8",
        )

    def install_hook_scripts(self, *script_names: str) -> None:
        """
        Copy the real hook scripts under test into the scratch plugin.

        :param script_names: File names within the hooks directory.
        """
        install_hook_scripts_into(self.plugin_root, *script_names)

    def reject_every_commit(self) -> None:
        """
        Give the project a pre-commit hook that rejects every commit, as the project's own
        checks do on the notes branch, which carries none of the files they check.
        """
        self.install_git_hook(
            hook=GitHook.PRE_COMMIT, script=DatasetLocation.REJECTING_PRE_COMMIT_HOOK
        )

    def ignore_every_file(self) -> None:
        """
        Have this clone ignore every file, as a person's own list of ignored files may
        ignore those of the notes branch.
        """
        exclusions = self.run_git(
            GitSubcommand.REVISION_PARSE, GitOption.GIT_PATH, "info/exclude"
        ).stdout
        self.write(relative_path=exclusions.strip(), content="*\n")

    def install_git_hook(self, *, hook: GitHook, script: Path) -> None:
        """
        Give the project a git hook.

        :param hook: The hook git runs the script as.
        :param script: The script to copy.
        """
        hooks = (
            self.project_root
            / self.run_git(
                GitSubcommand.REVISION_PARSE, GitOption.GIT_PATH, "hooks"
            ).stdout.strip()
        )
        hooks.mkdir(parents=True, exist_ok=True)
        shutil.copy(script, hooks / hook)

    def fail_after_every_checkout(self) -> None:
        """
        Give the project a post-checkout hook that fails, as the project's own tools do on
        the notes branch, which carries no configuration for them.
        """
        self.install_git_hook(
            hook=GitHook.POST_CHECKOUT, script=DatasetLocation.REJECTING_PRE_COMMIT_HOOK
        )

    def install_stack_configuration(self, *, content: str) -> Path:
        """
        Write the package's shipped ``stack.toml`` defaults into the scratch checkout,
        beside the shell file the personal-notes override is fetched through.

        :param content: The configuration to write.
        :return: The path :meth:`basstler.stack.settings.Configuration.load` should be pointed at.
        """
        self.install_hook_scripts(
            PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.value.name
        )
        written = (
            self.checkout_root
            / PackageSourceFile.SOURCE
            / PackageLocation.DIRECTORY.value.name
            / PackageLocation.STACK_CONFIGURATION.value.name
        )
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(content, encoding="utf-8")
        return written

    def install_package(self) -> None:
        """
        Copy the real :mod:`basstler` package into the scratch checkout.
        """
        install_package_into(self.checkout_root)

    def replace_package_module(self, *, module: ModuleType, stand_in: Path) -> None:
        """
        Put *stand_in* in place of *module* in the scratch checkout's package.

        :param module: The real module, whose file is replaced.
        :param stand_in: The module to run in its place.
        """
        shutil.copy(
            stand_in,
            self.checkout_root
            / Path(module.__file__).resolve().relative_to(RepositoryLocation.ROOT),
        )

    def install_command(self, **overrides: str) -> str:
        """
        :param overrides: Variables the run sets.
        :return: The command the scratch plugin's shell configuration installs the
            package with, as a hint names it.
        """
        return self.configuration_output(
            command=ShellConfigurationFunction.PRINT_BASSTLER_INSTALL_COMMAND,
            **overrides,
        ).strip()

    def configuration_value(self, *, variable_name: str) -> str:
        """
        :param variable_name: A variable the scratch plugin's shell configuration assigns.
        :return: Its value once that configuration is sourced in the project.
        """
        return self.configuration_output(command=f'printf "%s" "${{{variable_name}}}"')

    def configuration_output(self, *, command: str, **overrides: str) -> str:
        """
        :param command: A shell command run once the scratch plugin's configuration is
            sourced in the project, such as a call to one of its functions.
        :param overrides: Variables the run sets.
        :return: What it printed.
        """
        self.install_hook_scripts(
            PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.value.name
        )
        script = (
            self.plugin_root
            / PluginLocation.HOOKS.value.name
            / PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.value.name
        )
        return subprocess.run(
            Bash.locate(environment=os.environ).command(
                "-c", f'source "{script}" && {command}'
            ),
            cwd=self.project_root,
            capture_output=True,
            encoding="utf-8",
            check=True,
            env=self.runner_environment(**overrides),
        ).stdout

    def record_complete_package(self) -> None:
        """
        Record the package's environment as holding everything the package declares now.
        """
        self.configuration_output(
            command=f"{ShellConfigurationFunction.RECORD_COMPLETE_PACKAGE}"
            f' "$({ShellConfigurationFunction.PACKAGE_DECLARATIONS_DIGEST})"'
        )

    def install_package_environment(self, **overrides: str) -> Path:
        """
        Stand in for the package's own environment, as a set up machine has one: a script
        running this suite's interpreter, recording the package as installed for the plugin
        and the declarations as they are now.

        :return: The interpreter written.
        :raises IncompleteSuiteEnvironmentError: When the suite's interpreter lacks the
            full package, which a session start would install into the suite's own
            environment.
        """
        if not any(distributions(name=Distribution.META_PACKAGE)):
            raise IncompleteSuiteEnvironmentError(interpreter=Path(sys.executable))
        # Sourcing the configuration is slow on Windows, so one run answers all of it.
        (
            interpreter,
            source_file,
            digest_file,
            declarations_file,
            source,
            digest,
            declarations,
        ) = self.configuration_output(
            command='printf "%s\\0"'
            f' "${{{ConfigurationVariable.ENVIRONMENT_INTERPRETER}}}"'
            f' "${{{ConfigurationVariable.INSTALLED_SOURCE_FILE}}}"'
            f' "${{{ConfigurationVariable.INSTALLED_PLUGIN_DIGEST_FILE}}}"'
            f' "${{{ConfigurationVariable.INSTALLED_DECLARATIONS_FILE}}}"'
            f" && {ShellConfigurationFunction.BASSTLER_PACKAGE_SOURCE}"
            " && printf '\\0'"
            f" && {ShellConfigurationFunction.PLUGIN_CONTENT_DIGEST}"
            " && printf '\\0'"
            f" && {ShellConfigurationFunction.PACKAGE_DECLARATIONS_DIGEST}",
            **overrides,
        ).split("\0")
        interpreter_path = write_interpreter_wrapper(Path(interpreter))
        TextFile(path=Path(source_file)).write(text=source)
        TextFile(path=Path(digest_file)).write(text=digest)
        TextFile(path=Path(declarations_file)).write(text=declarations)
        return interpreter_path

    def write_setup_prerequisites(self) -> None:
        """
        Write everything check-setup.sh requires of a set up plugin and project, apart from the
        personal-notes branch and CLAUDE.local.md, which session-start.sh writes.
        """
        shutil.copytree(
            DatasetLocation.SET_UP_CHECKOUT, self.checkout_root, dirs_exist_ok=True
        )
        shutil.copytree(
            DatasetLocation.SET_UP_PROJECT, self.project_root, dirs_exist_ok=True
        )

    def release_plugin_as(self, *, version: str) -> None:
        """
        Make the scratch plugin a released one, its manifest naming *version* as the
        release workflow's does.

        :param version: The version the manifest names, without the tag's ``v``.
        """
        manifest = {
            PluginManifestKey.NAME: PluginManifest.from_this_plugin().name,
            PluginManifestKey.VERSION: version,
        }
        manifest_path = self.plugin_root / SetupPrerequisiteFile.PLUGIN_MANIFEST
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    @property
    def layout_variables(self) -> dict[str, str]:
        """
        :return: The variables that keep a run inside the scratch layout: the package's
            home and the user's configuration in it, and the project itself as the
            repository releases are read from; and no wait between two pushes.
        """
        return {
            ConfigurationVariable.HOME: str(self.basstler_home),
            UserDirectoryVariable.CONFIGURATION_HOME.variable: str(
                self.user_configuration
            ),
            ConfigurationVariable.REPOSITORY_URL: str(self.project_root),
            ConfigurationVariable.PUSH_WAIT_SECONDS: "0",
        }

    def runner_environment(self, **overrides: str) -> dict[str, str]:
        """
        :param overrides: Variables a run sets.
        :return: The environment a hook runs with here: this process's own, scrubbed of
            everything that could change what a test asserts (see
            :class:`ScrubbedEnvironmentPrefix`), with :attr:`layout_variables` set.
        """
        return self.hook_runner(script_path=Path()).environment(
            overrides={**self.layout_variables, **overrides}
        )

    def hook_runner(self, *, script_path: Path) -> BashScriptRunner:
        """
        :param script_path: The script to run.
        :return: A runner for it from the project root, scrubbing what
            :class:`ScrubbedEnvironmentPrefix` names.
        """
        return BashScriptRunner(
            project_root=self.project_root,
            removed_variable_prefixes=tuple(ScrubbedEnvironmentPrefix),
            script_path=script_path,
        )

    def run_hook_script(
        self,
        *arguments: str,
        script_name: str,
        **environment_overrides: str,
    ) -> subprocess.CompletedProcess[str]:
        """
        Run one of the installed hook scripts from the project root, against an
        environment scrubbed of everything that could change what a test asserts (see
        :class:`ScrubbedEnvironmentPrefix`), with :attr:`layout_variables` set.

        Returns the finished process rather than asserting on it, since a hook's exit
        code and stderr are often what a test is about.

        :param script_name: File name within the scratch layout's hooks directory.
        :param arguments: The arguments to pass to the script.
        :param environment_overrides: Variables to set for this run, for the tests that
            exercise resolution from the environment.
        :return: The finished subprocess.
        """
        return self.hook_runner(
            script_path=self.plugin_root / PluginLocation.HOOKS.value.name / script_name
        ).run(*arguments, **{**self.layout_variables, **environment_overrides})

    def run_save_twice_at_once(self, *, script_name: str) -> None:
        """
        Run a saving script whose push waits for a second run of the same script, as when
        two sessions of one clone save at the same moment.

        :param script_name: File name within the scratch layout's hooks directory.
        """
        self.install_git_hook(
            hook=GitHook.PRE_PUSH, script=DatasetLocation.SECOND_SAVE_HOOK
        )
        script = self.plugin_root / PluginLocation.HOOKS.value.name / script_name
        self.run_hook_script(
            script_name=script_name, SECOND_SAVE_SCRIPT=script.as_posix()
        )

    def write(self, *, relative_path: str | os.PathLike[str], content: str) -> Path:
        """
        Write a file in the project root, creating any missing parent directories.

        :param relative_path: Path relative to the project root.
        :param content: The file's contents.
        :return: The path written to.
        """
        destination = self.project_root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        return destination

    def commit_everything(self, *, message: str) -> None:
        """
        Stage every change in the project root and commit it.

        :param message: The commit message.
        """
        self.run_git(GitSubcommand.ADD, GitOption.ALL_CHANGES)
        self.run_git(GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, message)

    def publish_notes_branch(
        self, *, files: Mapping[str | os.PathLike[str], str]
    ) -> None:
        """
        Push *files* to the notes branch on the notes remote, then leave the repository
        on a work branch that does not carry them.

        Keeping them off the work branch matches how the hooks are really used: notes
        exist only on the notes branch, and are fetched rather than checked out.

        :param files: File contents, keyed by path relative to the project root.
        """
        self.run_git(
            GitSubcommand.CHECKOUT,
            GitOption.QUIET,
            GitOption.NEW_BRANCH,
            ScratchBranch.PERSONAL_NOTES,
        )
        for relative_path, content in files.items():
            self.write(relative_path=relative_path, content=content)
        self.commit_everything(message="bootstrap personal-notes")
        self.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            str(self.notes_remote_path),
            ScratchBranch.PERSONAL_NOTES,
        )

        self.run_git(
            GitSubcommand.CHECKOUT,
            GitOption.QUIET,
            GitOption.NEW_BRANCH,
            ScratchBranch.WORK,
        )
        for relative_path in files:
            (self.project_root / relative_path).unlink()
        self.commit_everything(message="drop the notes from the work branch")

    def remove_from_notes_branch(
        self, *, relative_path: str | os.PathLike[str]
    ) -> None:
        """
        Delete a file from the notes branch and push the deletion, for the tests whose
        subject is a notes branch that carries everything except one thing.

        :param relative_path: Path relative to the project root.
        """
        self.run_git(
            GitSubcommand.CHECKOUT, GitOption.QUIET, ScratchBranch.PERSONAL_NOTES
        )
        (self.project_root / relative_path).unlink()
        self.commit_everything(message=f"drop {relative_path}")
        self.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            str(self.notes_remote_path),
            ScratchBranch.PERSONAL_NOTES,
        )
        self.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, ScratchBranch.WORK)

    def clone_notes_branch(self, *, destination: Path) -> Path:
        """
        Check the notes branch out of the notes remote, for asserting against what a
        hook actually pushed rather than what it reported.

        :param destination: Where to put the checkout.
        :return: The checkout's path.
        """
        self.run_git(
            RemoteSubcommand.CLONE,
            GitOption.QUIET,
            GitOption.BRANCH,
            ScratchBranch.PERSONAL_NOTES,
            str(self.notes_remote_path),
            str(destination),
        )
        return destination

    def published_file(self, *, path: PurePosixPath) -> str | None:
        """
        :param path: A file's path on the notes branch.
        :return: *path*'s content on the notes remote's branch, if it exists there.
        """
        checkout = self.clone_notes_branch(
            destination=self.project_root.parent / "verify"
        )
        file = checkout / path
        return file.read_text(encoding="utf-8") if file.exists() else None

    def update_notes_branch_file(
        self, *, relative_path: str | os.PathLike[str], content: str
    ) -> None:
        """
        Change one file on the already-published notes branch, the way an edit made from
        another clone would reach it.

        :param relative_path: Path relative to the notes branch's root.
        :param content: The content to commit there.
        """
        checkout = self.project_root.parent / "notes-update-checkout"
        DirectoryTree(root=checkout).remove()
        self.clone_notes_branch(destination=checkout)
        write_scratch_git_settings(checkout)

        destination = checkout / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        self.run_git(GitSubcommand.ADD, relative_path, cwd=checkout)
        self.run_git(
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.MESSAGE,
            f"Set {relative_path}",
            cwd=checkout,
        )
        self.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            ScratchBranch.PERSONAL_NOTES,
            cwd=checkout,
        )
        DirectoryTree(root=checkout).remove()

    def fetch_notes_elsewhere_during_the_next_fetch(self, *, new_notes: Path) -> None:
        """
        Publish two new states of the notes, and have another session of this clone
        fetch the first while the next fetch downloads the second.

        :param new_notes: The file of the notes branch both states write.
        """
        self.update_notes_branch_file(relative_path=new_notes, content="first\n")
        self.run_git(
            GitSubcommand.REMOTE,
            RemoteAction.ADD,
            "notes",
            self.notes_remote_path.as_posix(),
        )
        self.resolve_notes_remote_to(remote=Path("notes"))
        self.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, "notes")
        elsewhere = (
            f"git --git-dir={(self.project_root / '.git').as_posix()} "
            f"{GitSubcommand.UPDATE_REFERENCE} "
            f"{FetchedBranchReference.PERSONAL_NOTES} "
            f"{ReferenceNamespace.REMOTE_BRANCHES}/notes/{ScratchBranch.PERSONAL_NOTES} &&"
        )
        # The remote's side runs this hook in place of packing what the fetch lacks, and
        # a fetch that lacks nothing any more does not start it.
        self.run_git(
            GitSubcommand.CONFIGURATION,
            NamedConfigurationKey.REMOTE_UPLOAD_PACK.key(name="notes"),
            shlex.join(
                [
                    LocatedProgram.GIT,
                    GitOption.CONFIGURATION,
                    f"{GitConfigurationKey.UPLOAD_PACK_OBJECTS_HOOK}={elsewhere}",
                    GitSubcommand.UPLOAD_PACK,
                ]
            ),
        )
        self.update_notes_branch_file(relative_path=new_notes, content="second\n")

    def publish_origin_notes_branch(
        self, *, files: Mapping[str | os.PathLike[str], str]
    ) -> None:
        """
        Push *files*, and nothing else, as the notes branch of ``origin``, adding
        ``origin`` as a bare repository when the clone has none.

        :param files: File contents, keyed by path relative to the branch's root.
        """
        if self.work_remote_path is None:
            self.work_remote_path = initialize_bare_repository(
                self.project_root.parent / "work-remote.git"
            )
            self.add_remote(name="origin", url=str(self.work_remote_path))
        checkout = self.project_root.parent / "origin-notes-checkout"
        DirectoryTree(root=checkout).remove()
        self.run_git(
            GitSubcommand.INITIALIZE,
            GitOption.QUIET,
            f"--initial-branch={ScratchBranch.PERSONAL_NOTES}",
            str(checkout),
        )
        write_scratch_git_settings(checkout)
        for relative_path, content in files.items():
            destination = checkout / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            TextFile(path=destination).write(text=content)
        self.run_git(GitSubcommand.ADD, GitOption.ALL_CHANGES, cwd=checkout)
        self.run_git(
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.MESSAGE,
            "Publish origin's notes",
            cwd=checkout,
        )
        self.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            GitOption.FORCE,
            str(self.work_remote_path),
            ScratchBranch.PERSONAL_NOTES,
            cwd=checkout,
        )
        DirectoryTree(root=checkout).remove()

    def origin_notes_file(self, *, path: PurePosixPath) -> str:
        """
        :param path: The path of a file the notes branch of ``origin`` holds.
        :return: Its text there.
        """
        return self.run_git(
            GitSubcommand.SHOW,
            f"{ScratchBranch.PERSONAL_NOTES}:{path.as_posix()}",
            cwd=self.work_remote_path,
        ).stdout

    def point_origin_at(self, *, notes_repository: str) -> None:
        """
        Make ``origin``'s notes branch hold nothing but a pointer.

        :param notes_repository: The repository the pointer is to name.
        """
        self.publish_origin_notes_branch(
            files={
                ProjectLocation.NOTES_REPOSITORY_POINTER: (
                    self.notes_repository_pointer(repository=notes_repository)
                )
            }
        )

    def notes_repository_pointer(self, *, repository: str) -> str:
        """
        :param repository: The notes repository the pointer is to name.
        :return: The content of a pointer naming it, as the shell configuration reads it.
        """
        pointer = self.project_root.parent / "notes-repository-pointer"
        pointer.unlink(missing_ok=True)
        self.run_git(
            GitSubcommand.CONFIGURATION,
            GitOption.FILE,
            str(pointer),
            self.configuration_value(
                variable_name=ConfigurationVariable.NOTES_REPOSITORY_POINTER_KEY
            ),
            repository,
        )
        content = TextFile(path=pointer).read()
        pointer.unlink()
        return content

    def serve_origin_as(self, *, clone_url: str) -> None:
        """
        Name ``origin`` by *clone_url*, which git serves from a bare repository standing
        in for the project's own remote.

        :param clone_url: The URL ``origin`` is to name.
        """
        if self.work_remote_path is None:
            self.work_remote_path = initialize_bare_repository(
                self.project_root.parent / "work-remote.git"
            )
            self.run_git(
                GitSubcommand.REMOTE, RemoteAction.ADD, RemoteName.ORIGIN, clone_url
            )
        else:
            self.run_git(
                GitSubcommand.REMOTE, RemoteAction.SET_URL, RemoteName.ORIGIN, clone_url
            )
        self.run_git(
            GitSubcommand.CONFIGURATION,
            self.url_rewriting_key(replacement=str(self.work_remote_path)),
            clone_url,
        )

    def serve_notes_remote_as(self, *, clone_url: str) -> None:
        """
        Name the notes remote by *clone_url*, which git serves from this repository's
        own notes remote.

        :param clone_url: The URL the notes remote is to name.
        """
        self.serve_url_from_notes_remote(clone_url=clone_url)
        self.run_git(
            GitSubcommand.CONFIGURATION,
            PersonalNotesSetting.REMOTE.git_config_key,
            clone_url,
        )

    def serve_url_from_notes_remote(self, *, clone_url: str) -> None:
        """
        Let git serve *clone_url* from this repository's own notes remote, without
        naming it anywhere.

        :param clone_url: The URL.
        """
        self.run_git(
            GitSubcommand.CONFIGURATION,
            self.url_rewriting_key(replacement=str(self.notes_remote_path)),
            clone_url,
        )

    def keep_notes_inside_the_project(self, *, relative_path: PurePosixPath) -> None:
        """
        Put a copy of the notes remote inside the project's directory.

        :param relative_path: Where, from the project's root.
        """
        self.run_git(
            *(
                RemoteSubcommand.CLONE,
                GitOption.QUIET,
                GitOption.BARE,
                str(self.notes_remote_path),
            ),
            str(self.project_root / relative_path),
        )

    @staticmethod
    def url_rewriting_key(*, replacement: str) -> str:
        """
        :param replacement: The URL or path git is to use in place of the rewritten URL.
        :return: The git setting that makes a URL resolve to *replacement*.
        """
        return f"url.{replacement}.insteadOf"

    def resolve_notes_remote_to(self, *, remote: Path | None = None) -> None:
        """
        Point the personal-notes remote at *remote* through local git config.

        :param remote: The remote the hooks should resolve to, defaulting to this
            repository's own notes remote.
        """
        self.run_git(
            GitSubcommand.CONFIGURATION,
            PersonalNotesSetting.REMOTE.git_config_key,
            str(self.notes_remote_path if remote is None else remote),
        )

    def track_notes_on_fork(self) -> None:
        """
        Make the current branch's upstream a second remote, ``fork``, that has the notes
        branch too.
        """
        self.run_git(
            GitSubcommand.REMOTE, RemoteAction.ADD, "fork", str(self.notes_remote_path)
        )
        self.run_git(RemoteSubcommand.PUSH, GitOption.QUIET, "fork", ScratchBranch.WORK)
        self.run_git(
            GitSubcommand.BRANCH,
            GitOption.QUIET,
            GitOption.TRACKED_BRANCH,
            f"fork/{ScratchBranch.WORK}",
        )
