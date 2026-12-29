"""
Tests that saving goes only to the notes repository that is named, whichever hook saves
and however the repository is named, run against local bare repositories.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

import pytest

from basstler.bash import LocatedProgram
from basstler.environment import GitCheckoutVariable
from basstler.git_vocabulary.configuration import NamedConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import (
    PluginLocation,
    ProjectLocation,
    RepositoryStateLocation,
)
from basstler.personal_notes import access
from basstler.plan.locations import PlanPluginLocation
from basstler.plan_site import build_start
from basstler.setup.locations import SetupPluginLocation
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.environment import (
    MeanwhileHookVariable,
    AnotherSessionStubVariable,
    ConfigurationVariable,
    FailingFetchStubVariable,
    ScriptRunningHookVariable,
    SearchPathVariable,
)
from basstler_testing.constants.notes import (
    KEPT_NOTES_PATH,
    AddressOfAnotherRepository,
    AddressOfNoRepository,
    AddressOfTheProject,
    AddressOnThisComputer,
    RepositoryAddressSample,
    ScratchBranch,
)
from basstler_testing.constants.paths import DatasetLocation, PersonalNotesPath
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
)
from basstler_testing.fixture_plans import dataset_plan_repository
from basstler_testing.hooks.session_start_summary import (
    SummaryLine,
    SummaryMessage,
    summary_message,
    summary_value,
)
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitHook,
    GitIdentity,
    ScratchRepository,
)
from basstler_testing.recorded_hook_start import RecordedHookStart
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree

from .test_save_plan import DatasetPlan

# %% the project, its older notes and the repository its notes are kept in

NOTES = "- a line only the notes repository may hold\n"
"""
The personal notes a session wrote and saves.
"""


@dataclass(frozen=True, kw_only=True)
class SaveCommand:
    """
    A hook that saves something to the notes branch.
    """

    script_name: str
    """
    The hook's file name.
    """

    arguments: tuple[str, ...] = ()
    """
    What the hook is given, each path from the project root, where it runs.
    """

    def __str__(self) -> str:
        """
        :return: The hook's name, which names the test's case.
        """
        return self.script_name


FILE_SAVE = SaveCommand(
    script_name=PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT.name,
    arguments=(
        *("--source", "README.md"),
        *("--destination", ".claude/personal/a-file.md"),
        *("--message", "Add a file"),
    ),
)
"""
The hook that saves any one file.
"""

IDENTITY_SAVE = SaveCommand(
    script_name=SetupPluginLocation.GIT_IDENTITY_SAVING_SCRIPT.name,
    arguments=(
        *("--name", SCRATCH_IDENTITY.name),
        *("--email", SCRATCH_IDENTITY.email),
    ),
)
"""
The hook that saves who commits.
"""

SAVE_COMMANDS = [
    SaveCommand(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name),
    SaveCommand(
        script_name=PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT.name,
        arguments=("--source", "README.md"),
    ),
    SaveCommand(
        script_name=PlanPluginLocation.PLAN_SAVING_SCRIPT.name,
        arguments=(
            DatasetPlan.IDENTIFIER,
            *("--manifest", str(DatasetLocation.PLAN.value)),
            *("--roadmap", str(DatasetLocation.ROADMAP.value)),
        ),
    ),
    SaveCommand(script_name=PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name),
    IDENTITY_SAVE,
    FILE_SAVE,
]
"""
Every hook that saves to the notes branch.
"""


@dataclass(kw_only=True)
class ProjectWithNotesElsewhere:
    """
    A project whose branch tracks ``origin``, and whose notes are kept in another
    repository.
    """

    repository: ScratchRepository
    """
    The project's clone; its notes remote is the repository its notes are kept in.
    """

    variables: dict[str, str] = field(default_factory=dict)
    """
    The environment every hook runs with.
    """

    def run(
        self, *, script_name: str, arguments: tuple[str, ...] = ()
    ) -> subprocess.CompletedProcess[str]:
        """
        :param script_name: The hook's file name.
        :param arguments: What it is given.
        :return: The finished process.
        """
        return self.repository.run_hook_script(
            *arguments, script_name=script_name, **self.variables
        )

    def save(self, *, command: SaveCommand) -> subprocess.CompletedProcess[str]:
        """
        :param command: The hook that saves.
        :return: The finished process.
        """
        return self.run(script_name=command.script_name, arguments=command.arguments)

    def local_instructions(self) -> str:
        """
        :return: The local instructions as they are now.
        """
        return TextFile(
            path=self.repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
        ).read()

    def notes_commits(self) -> dict[str, str]:
        """
        :return: The commit of the notes branch at each configured remote.
        """
        return {
            remote: self.repository.run_git(
                RemoteSubcommand.LIST_REMOTE,
                remote,
                f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
            ).stdout
            for remote in self.repository.run_git(GitSubcommand.REMOTE).stdout.split()
        }

    def fetched_from_origin(self) -> str:
        """
        :return: The commit of ``origin``'s notes branch, now among the clone's objects.
        """
        self.repository.run_git(
            RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN
        )
        return self.repository.run_git(
            GitSubcommand.REVISION_PARSE, f"origin/{ScratchBranch.PERSONAL_NOTES}"
        ).stdout.strip()

    def make_notes_repository_unreachable(self) -> Callable[[], Path]:
        """
        Move the notes repository to where nothing names it.

        :return: What moves it back.
        """
        path = self.repository.notes_remote_path
        return partial(path.rename(path.with_name("unreachable.git")).rename, path)

    def make_origin_unreachable(self) -> Callable[[], Path]:
        """
        Move ``origin`` to where nothing names it.

        :return: What moves it back.
        """
        path = self.repository.work_remote_path
        return partial(path.rename(path.with_name("unreachable.git")).rename, path)

    def track_a_fork_holding_notes(self) -> None:
        """
        Make the current branch's upstream a fork that has a notes branch too.
        """
        fork = self.repository.project_root.parent / "fork.git"
        self.repository.run_git(
            *(
                RemoteSubcommand.CLONE,
                GitOption.QUIET,
                GitOption.BARE,
                str(self.repository.notes_remote_path),
            ),
            str(fork),
        )
        self.repository.run_git(
            GitSubcommand.REMOTE, RemoteAction.ADD, "fork", str(fork)
        )
        self.repository.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            GitOption.SET_UPSTREAM,
            "fork",
            ScratchBranch.WORK,
        )

    def point_origin_at_the_notes_repository(
        self, *, older_notes: str | None = None
    ) -> None:
        """
        Leave only a pointer to the notes repository on ``origin``'s notes branch.

        :param older_notes: The personal notes left beside the pointer, if any.
        """
        self.repository.serve_url_from_notes_remote(
            clone_url=RepositoryAddressSample.URL
        )
        self.repository.publish_origin_notes_branch(
            files=(
                {}
                if older_notes is None
                else {ProjectLocation.PERSONAL_NOTES_DOCUMENT: older_notes}
            )
            | {
                ProjectLocation.NOTES_REPOSITORY_POINTER: (
                    self.repository.notes_repository_pointer(
                        repository=RepositoryAddressSample.URL
                    )
                )
            }
        )

    def move_the_pointer_to_a_fork(self) -> None:
        """
        Leave ``origin`` without a notes branch, and its pointer on the notes branch of
        a fork the current branch follows.
        """
        self.track_a_fork_holding_notes()
        self.repository.run_git(
            *(RemoteSubcommand.PUSH, GitOption.QUIET, GitOption.FORCE, "fork"),
            f"{self.fetched_from_origin()}:{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
        )
        self.repository.run_git(
            *(RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN),
            f":{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
        )


@pytest.fixture
def project(scratch_repository: ScratchRepository) -> ProjectWithNotesElsewhere:
    """
    :param scratch_repository: The initialized scratch repository and notes remote.
    :return: The project, whose ``origin`` has an older notes branch of its own and
        whose notes repository nothing names yet.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.SESSION_START_MESSAGES_SCRIPT.name,
        PluginLocation.SESSION_START_SCRIPT.name,
        PluginLocation.SESSION_RULES.name,
        PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name,
        *(command.script_name for command in SAVE_COMMANDS),
    )
    scratch_repository.install_package()
    scratch_repository.write(relative_path="README.md", content="a project\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.write(
        relative_path=ProjectLocation.LOCAL_PROJECT_SETTINGS,
        content='{"model": "any"}\n',
    )
    scratch_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS, content=NOTES
    )
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.GIT_IDENTITY: SCRATCH_IDENTITY.to_git_config_file()}
    )
    scratch_repository.run_git(
        GitSubcommand.BRANCH, GitOption.FORCE_DELETE, ScratchBranch.PERSONAL_NOTES
    )
    scratch_repository.publish_origin_notes_branch(
        files={"a-file.md": "saved before the notes moved\n"}
    )
    scratch_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.SET_UPSTREAM,
        RemoteName.ORIGIN,
        ScratchBranch.WORK,
    )
    return ProjectWithNotesElsewhere(repository=scratch_repository)


# %% the ways to name the notes repository


def name_in_git_config(project: ProjectWithNotesElsewhere) -> str:
    """
    Name the notes repository in the clone's git config.

    :return: Its address there.
    """
    project.repository.resolve_notes_remote_to()
    return str(project.repository.notes_remote_path)


def name_in_the_environment(project: ProjectWithNotesElsewhere) -> str:
    """
    Name the notes repository in the environment.

    :return: Its address there.
    """
    address = str(project.repository.notes_remote_path)
    project.variables[PersonalNotesSetting.REMOTE.environment_variable] = address
    return address


def name_by_a_followed_pointer(project: ProjectWithNotesElsewhere) -> str:
    """
    Name the notes repository by ``origin``'s pointer, which a session start followed.

    :return: Its address there.
    """
    project.point_origin_at_the_notes_repository()
    project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)
    project.repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS, content=NOTES
    )
    return RepositoryAddressSample.URL


def name_by_a_pointer_not_followed(project: ProjectWithNotesElsewhere) -> str:
    """
    Name the notes repository by ``origin``'s pointer, which no session start read yet.

    :return: Its address there.
    """
    project.point_origin_at_the_notes_repository()
    return RepositoryAddressSample.URL


NAMINGS = [
    name_in_git_config,
    name_in_the_environment,
    name_by_a_followed_pointer,
    name_by_a_pointer_not_followed,
]
"""
Every way to name the notes repository.
"""

Naming = Callable[[ProjectWithNotesElsewhere], str]
"""
One of :data:`NAMINGS`, which returns the address it names the repository by.
"""


# %% a notes repository that cannot be reached


@pytest.mark.parametrize("naming", NAMINGS)
@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_a_save_that_cannot_reach_the_named_repository_saves_nowhere(
    project: ProjectWithNotesElsewhere, command: SaveCommand, naming: Naming
):
    """
    The refusal names the repository, and what was to be saved stays where it is.
    """
    notes_address = naming(project)
    project.make_notes_repository_unreachable()
    commits_before = project.notes_commits()

    result = project.save(command=command)

    assert result.returncode != 0
    assert project.notes_commits() == commits_before
    assert notes_address in result.stderr
    assert project.local_instructions() == NOTES


def follow_a_fork(project: ProjectWithNotesElsewhere) -> None:
    """
    The branch follows a fork that has a notes branch too.
    """
    project.track_a_fork_holding_notes()


def follow_origin_under_a_second_name(project: ProjectWithNotesElsewhere) -> None:
    """
    The branch follows a second remote with ``origin``'s address.
    """
    project.repository.run_git(
        *(GitSubcommand.REMOTE, RemoteAction.ADD, "second-name"),
        project.repository.run_git(
            GitSubcommand.REMOTE, RemoteAction.GET_URL, RemoteName.ORIGIN
        ).stdout.strip(),
    )
    project.repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.SET_UPSTREAM,
        "second-name",
        ScratchBranch.WORK,
    )


def follow_the_project_under_another_name(project: ProjectWithNotesElsewhere) -> None:
    """
    The clone calls the project's own repository by another name than ``origin``.
    """
    project.repository.run_git(
        GitSubcommand.REMOTE, RemoteAction.RENAME, RemoteName.ORIGIN, "project"
    )


@pytest.mark.parametrize(
    "followed_remote",
    [
        follow_a_fork,
        follow_origin_under_a_second_name,
        follow_the_project_under_another_name,
    ],
)
@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_a_save_that_cannot_reach_the_named_repository_uses_no_other_remote(
    project: ProjectWithNotesElsewhere,
    command: SaveCommand,
    followed_remote: Callable[[ProjectWithNotesElsewhere], None],
):
    """
    Whatever remote the branch follows, and though that one has a notes branch.
    """
    project.repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    name_in_git_config(project)
    followed_remote(project)
    project.make_notes_repository_unreachable()
    commits_before = project.notes_commits()

    result = project.save(command=command)

    assert result.returncode != 0
    assert project.notes_commits() == commits_before


@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_a_refused_save_says_how_to_attach_the_named_repository(
    project: ProjectWithNotesElsewhere, command: SaveCommand
):
    """
    In a session that can attach it.
    """
    name_in_git_config(project)
    project.repository.replace_package_module(
        module=access, stand_in=DatasetLocation.NOTES_ACCESS_STUB
    )
    project.make_notes_repository_unreachable()

    result = project.save(command=command)

    assert access.__name__ in result.stderr.splitlines()


# %% a notes repository that can be reached


@pytest.mark.parametrize("naming", NAMINGS)
def test_a_save_reaches_the_named_repository_and_no_other(
    project: ProjectWithNotesElsewhere, naming: Naming
):
    """
    Also where no session start followed the pointer that names it.
    """
    naming(project)
    commits_before = project.notes_commits()

    result = project.run(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert (
        project.repository.published_file(path=ProjectLocation.PERSONAL_NOTES_DOCUMENT)
        == NOTES
    )
    assert project.notes_commits() == commits_before


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
@pytest.mark.parametrize("failing_fetch", [1, 2, 3])
def test_a_fetch_that_fails_during_a_save_does_not_hide_the_pointer(
    project: ProjectWithNotesElsewhere,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
    failing_fetch: int,
):
    """
    Whichever fetch from ``origin`` it is, nothing is saved beside the pointer.
    """
    name_by_a_pointer_not_followed(project)
    commit_before = project.notes_commits()["origin"]
    stub_bin.install(
        executable_name=LocatedProgram.GIT, stub_name="git_failing_one_fetch"
    )
    project.variables |= {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
        FailingFetchStubVariable.FAILING_FETCH: str(failing_fetch),
        FailingFetchStubVariable.FETCH_COUNT_FILE: str(tmp_path / "fetches"),
    }

    project.save(command=FILE_SAVE)

    assert project.notes_commits()["origin"] == commit_before


def test_a_pointer_that_cannot_be_recorded_is_followed_all_the_same(
    project: ProjectWithNotesElsewhere,
):
    """
    A file stands where the clone keeps what it records.
    """
    name_by_a_pointer_not_followed(project)
    project.repository.write(
        relative_path=Path(".git") / RepositoryStateLocation.DIRECTORY, content=""
    )
    commit_before = project.notes_commits()["origin"]

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 0, result.stderr
    assert project.notes_commits()["origin"] == commit_before


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_a_session_starting_during_a_save_does_not_hide_the_pointer(
    project: ProjectWithNotesElsewhere, stub_bin: ExecutableStubDirectory
):
    """
    A session of another worktree fetches the project's own notes branch after every
    fetch of the save, into the reference both share.
    """
    name_by_a_pointer_not_followed(project)
    commit_before = project.notes_commits()["origin"]
    stub_bin.install(
        executable_name=LocatedProgram.GIT, stub_name="git_with_another_session"
    )
    project.variables |= {
        SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
        AnotherSessionStubVariable.NOTES_BRANCH: ScratchBranch.PERSONAL_NOTES,
        AnotherSessionStubVariable.FETCHED_NOTES_REFERENCE: (
            FetchedBranchReference.PERSONAL_NOTES
        ),
    }

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 0, result.stderr
    assert project.notes_commits()["origin"] == commit_before
    assert (
        project.repository.published_file(path=ProjectLocation.GIT_IDENTITY)
        == SCRATCH_IDENTITY.to_git_config_file()
    )


@pytest.mark.parametrize("origin_is_named", [True, False])
def test_an_origin_that_does_not_answer_stops_the_save(
    project: ProjectWithNotesElsewhere, origin_is_named: bool
):
    """
    The branch follows a fork that has a notes branch, and only ``origin`` could say
    whether the notes are kept elsewhere.
    """
    if origin_is_named:
        project.repository.resolve_notes_remote_to(remote=Path("origin"))
    project.track_a_fork_holding_notes()
    commits_before = project.notes_commits()

    reachable = project.make_origin_unreachable()
    result = project.save(command=FILE_SAVE)
    reachable()

    assert result.returncode == 1
    assert project.notes_commits() == commits_before


def test_an_origin_without_a_notes_branch_leaves_the_fallback(
    project: ProjectWithNotesElsewhere,
):
    """
    Nothing is named, so the notes are saved to the fork the branch follows.
    """
    project.track_a_fork_holding_notes()
    project.repository.run_git(
        *(RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN),
        f":{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
    )
    commits_before = project.notes_commits()

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 0, result.stderr
    assert project.notes_commits()["fork"] != commits_before["fork"]


@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_a_save_goes_on_only_with_the_notes_repository_it_started_with(
    project: ProjectWithNotesElsewhere, command: SaveCommand
):
    """
    A save whose notes come from another repository after a refused push stops.
    """
    project.repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    project.track_a_fork_holding_notes()
    notes_branch = f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}"
    project.repository.run_git(
        *(RemoteSubcommand.PUSH, GitOption.QUIET, GitOption.FORCE, "fork"),
        f"{project.fetched_from_origin()}:{notes_branch}",
    )
    project.repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.MEANWHILE_HOOK
    )
    project.variables |= {
        MeanwhileHookVariable.WORKTREE: project.repository.project_root.as_posix(),
        MeanwhileHookVariable.COMMAND: f"{RemoteSubcommand.PUSH} {GitOption.QUIET} {RemoteName.ORIGIN} :{notes_branch}",
    }
    commits_before = project.notes_commits()

    result = project.save(command=command)

    assert result.returncode == 1
    assert project.notes_commits() == commits_before | {"origin": ""}


def test_the_pointer_of_another_remote_is_not_recorded_as_origins(
    project: ProjectWithNotesElsewhere,
):
    """
    The save it stops leaves the clone as it was, so other branches are saved as before.
    """
    project.point_origin_at_the_notes_repository()
    project.move_the_pointer_to_a_fork()
    project.make_notes_repository_unreachable()
    commits_before = project.notes_commits()

    result = project.save(command=FILE_SAVE)

    record = project.repository.project_root / ".git"
    assert result.returncode == 1
    assert project.notes_commits() == commits_before
    assert not (record / RepositoryStateLocation.NOTES_REPOSITORY_RECORD).exists()


def name_no_repository(project: ProjectWithNotesElsewhere) -> str:
    """
    :return: A pointer whose key is mistyped.
    """
    return project.repository.notes_repository_pointer(
        repository=RepositoryAddressSample.URL
    ).replace("repository =", "repositry =")


def name_the_project_on_another_host(project: ProjectWithNotesElsewhere) -> str:
    """
    :return: A pointer to a repository named like the project's own.
    """
    own = project.repository.work_remote_path
    return project.repository.notes_repository_pointer(
        repository=f"https://another.example/{own.parent.name}/{own.name}"
    )


@pytest.mark.parametrize(
    "pointer", [name_no_repository, name_the_project_on_another_host]
)
def test_a_pointer_that_cannot_be_followed_stops_the_save(
    project: ProjectWithNotesElsewhere,
    pointer: Callable[[ProjectWithNotesElsewhere], str],
):
    """
    The refusal names the pointer's file.
    """
    project.repository.publish_origin_notes_branch(
        files={ProjectLocation.NOTES_REPOSITORY_POINTER: pointer(project)}
    )
    commits_before = project.notes_commits()

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 1
    assert project.notes_commits() == commits_before
    assert ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix() in result.stderr


@pytest.mark.parametrize(
    ("text", "names_a_repository"),
    [
        *((sample, True) for sample in RepositoryAddressSample),
        *((sample, False) for sample in AddressOfNoRepository),
    ],
)
def test_the_scripts_follow_a_pointer_only_to_a_repositorys_address(
    scratch_repository: ScratchRepository, text: str, names_a_repository: bool
):
    """
    The scripts and the package tell an address from other text alike.
    """
    answer = scratch_repository.configuration_output(
        command='! can_be_pointed_to "${ADDRESS}" || printf yes', ADDRESS=text
    )

    assert answer == ("yes" if names_a_repository else "")


def test_the_scripts_follow_a_pointer_to_a_remote_of_the_clone(
    scratch_repository: ScratchRepository,
):
    """
    Whatever address the clone gives that remote.
    """
    remote_name = AddressOfNoRepository.MISSING_REMOTE
    scratch_repository.add_remote(name=remote_name, url=KEPT_NOTES_PATH.as_posix())

    answer = scratch_repository.configuration_output(
        command='! can_be_pointed_to "${ADDRESS}" || printf yes', ADDRESS=remote_name
    )

    assert answer == "yes"


@pytest.mark.parametrize(
    ("text", "is_the_project"),
    [
        *((address, True) for address in AddressOfTheProject),
        *((address, False) for address in AddressOfAnotherRepository),
    ],
)
def test_the_scripts_recognize_one_repository_in_every_form_of_its_address(
    scratch_repository: ScratchRepository, text: str, is_the_project: bool
):
    """
    The scripts and the package compare addresses alike.
    """
    answer = scratch_repository.configuration_output(
        command='! are_one_address "${ADDRESS}" "${PROJECT}" || printf yes',
        ADDRESS=text,
        PROJECT=AddressOfTheProject.URL,
    )

    assert answer == ("yes" if is_the_project else "")


def test_a_pointer_to_origin_in_another_form_leaves_the_notes_there(
    project: ProjectWithNotesElsewhere,
):
    """
    A pointer that moves the notes nowhere stops no save.
    """
    project.repository.serve_origin_as(clone_url=AddressOfTheProject.URL)
    project.repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                project.repository.notes_repository_pointer(
                    repository=AddressOfTheProject.SSH_ADDRESS
                )
            )
        }
    )
    commit_before = project.fetched_from_origin()

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 0, result.stderr
    assert project.fetched_from_origin() != commit_before


def test_notes_the_clone_cannot_store_are_not_reported_as_an_unreachable_origin(
    project: ProjectWithNotesElsewhere,
):
    """
    The refusal names the directory that cannot be written.
    """
    git_directory = project.repository.project_root / ".git"
    references = git_directory / "refs" / "basstler" / "notes-to-save"
    references.parent.mkdir(parents=True, exist_ok=True)
    references.write_bytes(b"")

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 1
    assert "git ls-remote origin" not in result.stderr
    assert git_directory.as_posix() in result.stderr


@pytest.mark.parametrize(
    "address",
    [
        AddressOfNoRepository.OPTION,
        AddressOfNoRepository.HELPER,
        AddressOfNoRepository.MISSING_REMOTE,
    ],
)
@pytest.mark.parametrize("is_on_origin", [True, False])
def test_a_pointer_must_name_a_repository(
    project: ProjectWithNotesElsewhere, address: str, is_on_origin: bool
):
    """
    The save is refused, whichever remote holds the pointer.
    """
    pointer = project.repository.notes_repository_pointer(repository=address)
    project.repository.publish_origin_notes_branch(
        files={ProjectLocation.NOTES_REPOSITORY_POINTER: pointer}
    )
    if not is_on_origin:
        project.move_the_pointer_to_a_fork()
    commits_before = project.notes_commits()

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 1
    assert project.notes_commits() == commits_before
    assert ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix() in result.stderr


@pytest.mark.parametrize("form", AddressOnThisComputer)
@pytest.mark.parametrize("is_on_origin", [True, False])
def test_a_pointer_is_not_followed_into_this_computer(
    project: ProjectWithNotesElsewhere, form: AddressOnThisComputer, is_on_origin: bool
):
    """
    Though a repository with a notes branch is there, nothing is saved to it.
    """
    repository = project.repository
    repository.keep_notes_inside_the_project(relative_path=KEPT_NOTES_PATH)
    address = form.in_project(
        project_root=repository.project_root, relative_path=KEPT_NOTES_PATH
    )
    repository.publish_origin_notes_branch(
        files={
            ProjectLocation.NOTES_REPOSITORY_POINTER: (
                repository.notes_repository_pointer(repository=address)
            )
        }
    )
    if not is_on_origin:
        project.move_the_pointer_to_a_fork()
    kept_notes = (
        RemoteSubcommand.LIST_REMOTE,
        str(repository.project_root / KEPT_NOTES_PATH),
    )
    commits_before = repository.run_git(*kept_notes).stdout

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 1
    assert repository.run_git(*kept_notes).stdout == commits_before
    assert ProjectLocation.NOTES_REPOSITORY_POINTER.as_posix() in result.stderr


def notes_remote_once_recorded(repository: ScratchRepository, *, text: str) -> str:
    """
    :param repository: A clone in which nothing else names the notes repository.
    :param text: What an earlier release recorded from the pointer, whatever it held.
    :return: The remote the scripts then take the notes from.
    """
    record = Path(
        repository.configuration_value(
            variable_name=ConfigurationVariable.NOTES_REPOSITORY_RECORD
        )
    )
    record.parent.mkdir(parents=True, exist_ok=True)
    TextFile(path=record).write(text=f"{text}\n")
    return repository.configuration_value(
        variable_name=ConfigurationVariable.NOTES_REMOTE
    )


@pytest.mark.parametrize(
    "text", [AddressOfNoRepository.OPTION, AddressOfNoRepository.MISSING_REMOTE]
)
def test_a_recorded_text_that_names_no_repository_is_not_used(
    scratch_repository: ScratchRepository, text: str
):
    """
    The notes stay on the default remote.
    """
    remote = notes_remote_once_recorded(scratch_repository, text=text)

    assert remote == PersonalNotesSetting.REMOTE.default


@pytest.mark.parametrize("form", AddressOnThisComputer)
def test_a_recorded_address_on_this_computer_is_not_used(
    scratch_repository: ScratchRepository, form: AddressOnThisComputer
):
    """
    The notes stay on the default remote.
    """
    address = form.in_project(
        project_root=scratch_repository.project_root,
        relative_path=KEPT_NOTES_PATH,
    )

    remote = notes_remote_once_recorded(scratch_repository, text=address)

    assert remote == PersonalNotesSetting.REMOTE.default


def test_the_session_start_follows_no_pointer_that_names_no_repository(
    project: ProjectWithNotesElsewhere,
):
    """
    The summary names the pointer's file, and nothing is recorded.
    """
    pointer = project.repository.notes_repository_pointer(
        repository=AddressOfNoRepository.HELPER
    )
    project.repository.publish_origin_notes_branch(
        files={ProjectLocation.NOTES_REPOSITORY_POINTER: pointer}
    )

    result = project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)

    record = project.repository.project_root / ".git"
    assert summary_value(
        result.stdout, SummaryLine.NOTES_REPOSITORY
    ) == summary_message(
        SummaryMessage.NOTES_REPOSITORY_POINTER_UNREADABLE,
        ProjectLocation.NOTES_REPOSITORY_POINTER,
    )
    assert not (record / RepositoryStateLocation.NOTES_REPOSITORY_RECORD).exists()


def test_notes_are_saved_on_an_origin_that_is_named_beside_its_pointer(
    project: ProjectWithNotesElsewhere,
):
    """
    What names ``origin`` wins over the pointer.
    """
    project.point_origin_at_the_notes_repository()
    project.variables[PersonalNotesSetting.REMOTE.environment_variable] = "origin"
    commit_before = project.notes_commits()["origin"]

    result = project.save(command=FILE_SAVE)

    assert result.returncode == 0, result.stderr
    assert project.notes_commits()["origin"] != commit_before


@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_a_named_repository_without_a_notes_branch_gets_nothing_saved_elsewhere(
    project: ProjectWithNotesElsewhere, command: SaveCommand
):
    """
    The refusal names the hook that creates the branch there.
    """
    name_in_git_config(project)
    project.repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        str(project.repository.notes_remote_path),
        f":{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
    )
    commits_before = project.notes_commits()

    result = project.save(command=command)

    assert result.returncode != 0
    assert project.notes_commits() == commits_before
    assert PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name in result.stderr


def test_an_edit_whose_save_was_refused_is_saved_by_the_next_save(
    project: ProjectWithNotesElsewhere,
):
    """
    The project's own repository holds the notes as they were before they moved.
    """
    project.repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content="- a rule\n"
    )
    project.point_origin_at_the_notes_repository(older_notes="- a rule\n")
    project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)
    edited = project.local_instructions().replace("- a rule\n", f"- a rule\n{NOTES}")
    project.repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS, content=edited
    )
    save = SaveCommand(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name)

    reachable = project.make_notes_repository_unreachable()
    refused = project.save(command=save)
    reachable()
    saved = project.save(command=save)

    assert (refused.returncode, saved.returncode) == (1, 0)
    assert (
        project.repository.published_file(path=ProjectLocation.PERSONAL_NOTES_DOCUMENT)
        == f"- a rule\n{NOTES}"
    )
    assert project.local_instructions() == edited


def test_notes_read_from_one_repository_are_no_record_of_anothers(
    project: ProjectWithNotesElsewhere,
):
    """
    An edit of what the project's own repository served, saved to the notes repository
    once it can be reached, is never taken for one that is saved already.
    """
    project.repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content="- a rule\n"
    )
    project.point_origin_at_the_notes_repository(older_notes=f"- a rule\n{NOTES}")
    reachable = project.make_notes_repository_unreachable()
    project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)
    reachable()

    result = project.run(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name)

    assert result.returncode == 1
    assert NOTES in project.local_instructions()


def test_a_setting_that_names_a_missing_remote_leaves_the_fallback(
    project: ProjectWithNotesElsewhere,
):
    """
    It names no repository, so the notes are saved where they were read.
    """
    project.repository.resolve_notes_remote_to(remote=Path("a-missing-remote"))
    commits_before = project.notes_commits()

    result = project.run(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name)

    assert result.returncode == 0, result.stderr
    assert project.notes_commits() != commits_before


@pytest.mark.parametrize("notes_repository_is_reachable", [True, False])
def test_a_missing_origin_does_not_hide_the_pointer(
    project: ProjectWithNotesElsewhere, notes_repository_is_reachable: bool
):
    """
    The clone calls the project's own repository by another name.
    """
    project.point_origin_at_the_notes_repository()
    project.repository.run_git(
        GitSubcommand.REMOTE, RemoteAction.RENAME, RemoteName.ORIGIN, "project"
    )
    if not notes_repository_is_reachable:
        project.make_notes_repository_unreachable()
    commits_before = project.notes_commits()

    result = project.run(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name)

    assert (result.returncode == 0) is notes_repository_is_reachable
    assert project.notes_commits() == commits_before


@pytest.mark.parametrize("the_branch_follows_a_fork", [True, False])
def test_a_setting_naming_a_missing_remote_does_not_hide_the_pointer(
    project: ProjectWithNotesElsewhere, the_branch_follows_a_fork: bool
):
    """
    Nothing is saved beside the pointer, nor on a fork whose notes branch holds none.
    """
    project.point_origin_at_the_notes_repository()
    if the_branch_follows_a_fork:
        project.track_a_fork_holding_notes()
    project.repository.resolve_notes_remote_to(remote=Path("a-missing-remote"))
    commits_before = project.notes_commits()

    result = project.run(script_name=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name)

    assert result.returncode == 1
    assert project.notes_commits() == commits_before


# %% creating the branch


def create_branch(
    project: ProjectWithNotesElsewhere,
) -> subprocess.CompletedProcess[str]:
    """
    :param project: The project to create the notes branch from.
    :return: The finished process of the hook that creates it.
    """
    return project.run(
        script_name=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.name
    )


def test_the_branch_is_created_in_the_named_repository_whatever_origin_holds(
    project: ProjectWithNotesElsewhere,
):
    """
    The project's own repository has a notes branch from before the notes moved.
    """
    name_in_git_config(project)
    notes_remote = str(project.repository.notes_remote_path)
    notes_branch = f"{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}"
    project.repository.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, notes_remote, f":{notes_branch}"
    )
    commits_before = project.notes_commits()

    result = create_branch(project)

    assert result.returncode == 0, result.stderr
    assert project.repository.run_git(
        RemoteSubcommand.LIST_REMOTE, notes_remote, notes_branch
    ).stdout
    assert project.notes_commits() == commits_before


def test_creating_the_branch_in_an_unreachable_repository_leaves_no_branch_behind(
    project: ProjectWithNotesElsewhere,
):
    """
    So creating it again works once the repository can be reached.
    """
    name_in_git_config(project)
    project.make_notes_repository_unreachable()

    result = create_branch(project)

    assert result.returncode != 0
    assert str(project.repository.notes_remote_path) in result.stderr
    assert (
        project.repository.run_git(
            GitSubcommand.BRANCH, GitOption.LIST, ScratchBranch.PERSONAL_NOTES
        ).stdout
        == ""
    )


# %% the session start


@pytest.mark.parametrize(
    "naming",
    [name_in_git_config, name_in_the_environment, name_by_a_pointer_not_followed],
)
def test_the_session_start_says_the_named_repository_cannot_be_reached(
    project: ProjectWithNotesElsewhere, naming: Naming
):
    """
    Also where the project's own repository still serves an older notes branch.
    """
    notes_address = naming(project)
    project.make_notes_repository_unreachable()

    result = project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)

    assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
        SummaryMessage.NOTES_NOT_REACHED
    )
    assert notes_address in result.stdout
    assert (
        summary_message(
            SummaryMessage.NOTES_REPOSITORY_SECOND_POINTER,
            notes_address,
        )
        not in result.stdout
    )


def test_the_session_start_says_that_notes_read_from_a_fork_are_not_saved(
    project: ProjectWithNotesElsewhere,
):
    """
    The named repository, the only one saved to, cannot be reached.
    """
    name_in_git_config(project)
    project.repository.update_notes_branch_file(
        relative_path=ProjectLocation.PERSONAL_NOTES_DOCUMENT, content=NOTES
    )
    project.track_a_fork_holding_notes()
    project.make_notes_repository_unreachable()

    result = project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)

    assert "on 'fork'" in summary_value(result.stdout, SummaryLine.PERSONAL_NOTES)
    assert str(project.repository.notes_remote_path) in result.stdout


# %% saves git itself starts

IDENTITY_SAVED_BEFORE = GitIdentity(
    name="Somebody Before", email="somebody-before@example.com"
)
"""
The identity the notes hold until a test saves another.
"""


def linked_to(project: ProjectWithNotesElsewhere) -> ProjectWithNotesElsewhere:
    """
    :param project: A project whose notes repository is named.
    :return: A second worktree of it, with something staged, which has local
        instructions of its own to save.
    """
    repository = replace(
        project.repository,
        project_root=add_linked_worktree(
            checkout=project.repository.project_root, branch="linked"
        ),
    )
    for local_file in (
        ProjectLocation.LOCAL_PROJECT_SETTINGS,
        PersonalNotesPath.LOCAL_INSTRUCTIONS,
    ):
        saved_from = TextFile(path=project.repository.project_root / local_file)
        repository.write(relative_path=local_file, content=saved_from.read())
        saved_from.write(text="another worktree's own\n")
    repository.write(relative_path="staged-file", content="not committed yet\n")
    repository.run_git(GitSubcommand.ADD, "staged-file")
    return replace(project, repository=repository)


def heads_at(*, remote: Path, project: ProjectWithNotesElsewhere) -> dict[str, str]:
    """
    :param remote: A bare repository.
    :param project: The project it belongs to.
    :return: Each of its branches with the commit it holds.
    """
    listed = project.repository.run_git(
        GitSubcommand.FOR_EACH_REFERENCE,
        GitOption.FORMAT.join_value(value="%(refname:short) %(objectname)"),
        cwd=remote,
    )
    return dict(line.split() for line in listed.stdout.splitlines())


@pytest.mark.parametrize("start", GitStart)
@pytest.mark.parametrize("is_linked", [True, False])
@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_the_temporary_worktree_of_a_save_works_in_its_own_repository(
    project: ProjectWithNotesElsewhere,
    command: SaveCommand,
    is_linked: bool,
    start: GitStart,
):
    """
    One commit is added to the notes branch, and the checkout is left as it was,
    whatever git's environment names.
    """
    project.repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    project.repository.replace_package_module(
        module=build_start, stand_in=DatasetLocation.BUILD_START_STUB
    )
    name_in_git_config(project)
    project.repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=IDENTITY_SAVED_BEFORE.to_git_config_file(),
    )
    if is_linked:
        project = linked_to(project)
    checkout = project.repository.project_root
    notes_remote = project.repository.notes_remote_path
    origin = project.repository.work_remote_path
    state = CheckoutState.read(checkout=checkout)
    heads = heads_at(remote=notes_remote, project=project)
    origin_heads = heads_at(remote=origin, project=project)

    result = replace(project, variables=start.variables(checkout=checkout)).save(
        command=command
    )

    assert result.returncode == 0, result.stderr
    assert CheckoutState.read(checkout=checkout) == state
    assert heads_at(remote=origin, project=project) == origin_heads
    parent = project.repository.run_git(
        GitSubcommand.REVISION_PARSE,
        f"{ScratchBranch.PERSONAL_NOTES}~1",
        cwd=notes_remote,
    ).stdout.strip()
    saved = heads_at(remote=notes_remote, project=project)
    assert {**saved, ScratchBranch.PERSONAL_NOTES: parent} == heads


@pytest.mark.parametrize("start", GitStart)
@pytest.mark.parametrize("is_linked", [True, False])
def test_the_branch_is_created_in_a_repository_of_its_own(
    project: ProjectWithNotesElsewhere, is_linked: bool, start: GitStart
):
    """
    It holds the empty notes alone, and the checkout is left as it was.
    """
    name_in_git_config(project)
    notes_remote = project.repository.notes_remote_path
    project.repository.run_git(
        *(RemoteSubcommand.PUSH, GitOption.QUIET, str(notes_remote)),
        f":{ReferenceNamespace.BRANCHES}/{ScratchBranch.PERSONAL_NOTES}",
    )
    if is_linked:
        project = linked_to(project)
    checkout = project.repository.project_root
    state = CheckoutState.read(checkout=checkout)

    result = create_branch(
        replace(project, variables=start.variables(checkout=checkout))
    )

    assert result.returncode == 0, result.stderr
    assert CheckoutState.read(checkout=checkout) == state
    assert (
        project.repository.run_git(
            *(
                GitSubcommand.LIST_TREE,
                GitOption.RECURSIVE,
                GitOption.NAME_ONLY,
                ScratchBranch.PERSONAL_NOTES,
            ),
            cwd=notes_remote,
        ).stdout.strip()
        == ProjectLocation.PERSONAL_NOTES_DOCUMENT.as_posix()
    )


def test_no_temporary_worktree_is_added_to_a_repository_only_the_environment_names(
    project: ProjectWithNotesElsewhere,
):
    """
    Git would find no repository from the worktree's own directory without it, so the
    save is refused with nothing changed.
    """
    name_in_git_config(project)
    checkout = project.repository.project_root
    state = CheckoutState.read(checkout=checkout)
    commits_before = project.notes_commits()
    git_directory = checkout / ".git"
    moved = git_directory.rename(checkout.with_name("kept-elsewhere"))
    project.variables |= {
        GitCheckoutVariable.DIRECTORY: str(moved),
        GitCheckoutVariable.WORK_TREE: str(checkout),
    }

    result = project.save(command=FILE_SAVE)

    moved.rename(git_directory)
    assert result.returncode == 1
    assert GitCheckoutVariable.DIRECTORY in result.stderr
    assert project.notes_commits() == commits_before
    assert CheckoutState.read(checkout=checkout) == state


@pytest.mark.parametrize("start", GitStart)
def test_a_command_git_starts_works_on_the_worktree_it_is_started_in(
    project: ProjectWithNotesElsewhere, start: GitStart
):
    """
    A hook and an alias find the worktree git was run in, and not another one of the
    same repository.
    """
    name_in_git_config(project)
    project.repository.install_git_hook(
        hook=GitHook.PRE_COMMIT, script=DatasetLocation.SCRIPT_RUNNING_HOOK
    )
    linked = linked_to(project).repository
    commit_before = linked.git.run(GitSubcommand.REVISION_PARSE, SymbolicReference.HEAD)
    script = (
        linked.plugin_root
        / PluginLocation.HOOKS.value.name
        / PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT.name
    )
    arguments = {
        GitStart.ALIAS: (
            GitOption.CONFIGURATION,
            f"{NamedConfigurationKey.ALIAS.key(name='save')}=!{script.as_posix()}",
            "save",
        ),
        GitStart.HOOK: (
            GitSubcommand.COMMIT,
            GitOption.QUIET,
            GitOption.MESSAGE,
            "a commit",
        ),
    }

    result = subprocess.run(
        [LocatedProgram.GIT, *arguments[start]],
        cwd=linked.project_root,
        capture_output=True,
        encoding="utf-8",
        env=linked.runner_environment(
            **{ScriptRunningHookVariable.SCRIPT: script.as_posix()}
        ),
    )

    assert result.returncode == 0, result.stderr
    assert linked.published_file(path=ProjectLocation.PERSONAL_NOTES_DOCUMENT) == NOTES
    assert linked.git.checked_out_branch() == "linked"
    committed = linked.git.run(
        GitSubcommand.LOG,
        GitOption.SUBJECT_FORMAT,
        f"{commit_before}..{SymbolicReference.HEAD}",
    )
    assert committed == ("a commit" if start is GitStart.HOOK else "")


# %% saves a hook of the project starts during a push


def save_in_the_pre_push_hook(
    project: ProjectWithNotesElsewhere, *, command: SaveCommand
) -> dict[str, str]:
    """
    Name the project's notes repository, and give the project a hook that saves before
    every push, naming what it saves wherever git starts it.

    :param project: The project.
    :param command: The save the hook starts.
    :return: The variables the hook reads.
    """
    repository = project.repository
    name_in_git_config(project)
    repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    repository.replace_package_module(
        module=build_start, stand_in=DatasetLocation.BUILD_START_STUB
    )
    repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=IDENTITY_SAVED_BEFORE.to_git_config_file(),
    )
    repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.SCRIPT_RUNNING_HOOK
    )
    script = (
        repository.plugin_root / PluginLocation.HOOKS.value.name / command.script_name
    )
    source = repository.project_root / "README.md"
    arguments = [
        source.as_posix() if argument == source.name else argument
        for argument in command.arguments
    ]
    if command.script_name == PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT.name:
        arguments += ["--branch", ScratchBranch.WORK]
    return {
        ScriptRunningHookVariable.SCRIPT: script.as_posix(),
        ScriptRunningHookVariable.ARGUMENTS: "\n".join(arguments),
    }


@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_a_save_in_the_pre_push_hook_saves_once(
    project: ProjectWithNotesElsewhere, command: SaveCommand
):
    """
    The save's own push runs the hook as well, and the user's push goes through.
    """
    hook_variables = save_in_the_pre_push_hook(project, command=command)
    repository = project.repository
    notes_before = heads_at(remote=repository.notes_remote_path, project=project)
    origin_before = heads_at(remote=repository.work_remote_path, project=project)
    state = CheckoutState.read(checkout=repository.project_root)

    result = subprocess.run(
        [
            LocatedProgram.GIT,
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            f"{SymbolicReference.HEAD}:{ReferenceNamespace.BRANCHES}/pushed",
        ],
        cwd=repository.project_root,
        capture_output=True,
        encoding="utf-8",
        env=repository.runner_environment(**hook_variables),
    )

    assert result.returncode == 0, result.stderr
    assert CheckoutState.read(checkout=repository.project_root) == state
    assert heads_at(remote=repository.work_remote_path, project=project) == {
        **origin_before,
        "pushed": str(state.commit),
    }
    saved_on = repository.run_git(
        *(GitSubcommand.REVISION_PARSE, f"{ScratchBranch.PERSONAL_NOTES}~1"),
        cwd=repository.notes_remote_path,
    ).stdout.strip()
    assert saved_on == notes_before[ScratchBranch.PERSONAL_NOTES]


def test_a_hook_saves_another_file_than_the_push_it_runs_in(
    project: ProjectWithNotesElsewhere,
):
    """
    Both files are saved.
    """
    project.variables |= save_in_the_pre_push_hook(project, command=FILE_SAVE)
    repository = project.repository

    result = project.save(command=IDENTITY_SAVE)

    assert result.returncode == 0, result.stderr
    saved = [
        repository.run_git(
            GitSubcommand.SHOW,
            f"{ScratchBranch.PERSONAL_NOTES}:{path.as_posix()}",
            cwd=repository.notes_remote_path,
        ).stdout
        for path in (Path(".claude/personal/a-file.md"), ProjectLocation.GIT_IDENTITY)
    ]
    assert saved == [
        TextFile(path=repository.project_root / "README.md").read(),
        SCRATCH_IDENTITY.to_git_config_file(),
    ]


def test_the_later_version_a_hook_saves_of_a_file_is_kept(
    project: ProjectWithNotesElsewhere,
):
    """
    A notes save started during a notes push is saved too, and the push then does not
    replace it.
    """
    project.variables |= save_in_the_pre_push_hook(project, command=FILE_SAVE)
    repository = project.repository
    repository.write(relative_path="earlier.md", content="the earlier version\n")

    project.save(
        command=replace(
            FILE_SAVE,
            arguments=tuple(
                "earlier.md" if argument == "README.md" else argument
                for argument in FILE_SAVE.arguments
            ),
        )
    )

    assert (
        repository.published_file(path=Path(".claude/personal/a-file.md"))
        == TextFile(path=repository.project_root / "README.md").read()
    )


def test_a_save_a_hook_left_running_is_saved_after_the_push(
    project: ProjectWithNotesElsewhere,
):
    """
    It saves what the settings hold by then, whatever the push had saved of them.
    """
    name_in_git_config(project)
    repository = project.repository
    hook_start = RecordedHookStart.install_recorder(
        repository=repository, hook=GitHook.PRE_PUSH
    )
    settings_save = SaveCommand(
        script_name=PluginLocation.PERSONAL_SETTINGS_SAVING_SCRIPT.name
    )
    project.save(command=settings_save)
    settings = '{"model": "another"}\n'
    repository.write(
        relative_path=ProjectLocation.LOCAL_PROJECT_SETTINGS, content=settings
    )

    result = hook_start.run_afterwards(
        (
            repository.plugin_root
            / PluginLocation.HOOKS.value.name
            / settings_save.script_name
        ).as_posix()
    )

    assert result.returncode == 0, result.stderr
    assert (
        repository.published_file(path=PersonalNotesPath.SETTINGS_ON_NOTES_BRANCH)
        == settings
    )


@pytest.mark.parametrize("command", SAVE_COMMANDS, ids=str)
def test_the_push_of_a_save_runs_the_projects_pre_push_hook(
    project: ProjectWithNotesElsewhere, command: SaveCommand
):
    """
    A check a project makes before every push sees the notes too.
    """
    name_in_git_config(project)
    project.repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    project.repository.replace_package_module(
        module=build_start, stand_in=DatasetLocation.BUILD_START_STUB
    )
    project.repository.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY,
        content=IDENTITY_SAVED_BEFORE.to_git_config_file(),
    )
    hook_start = RecordedHookStart.install_recorder(
        repository=project.repository, hook=GitHook.PRE_PUSH
    )

    result = project.save(command=command)

    assert result.returncode == 0, result.stderr
    assert hook_start.variables_file.is_file()
