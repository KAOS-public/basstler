"""
Tests of every script pushing to the personal-notes branch, run against a local bare
repository: what it prints and returns when the push is refused, and what in the
clone does not stop it.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import pytest

import basstler.github
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.locations import PluginLocation, ProjectLocation
from basstler.plan.item_bootstrap.vocabulary import PlanSavingOption
from basstler.plan.locations import PlanPluginLocation
from basstler_testing.constants.environment import (
    ConfigurationVariable,
    MeanwhileHookVariable,
)
from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import (
    DatasetLocation,
    PersonalNotesPath,
    RepositoryLocation,
)
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fixture_plans import dataset_plan_repository
from basstler_testing.saves_during_a_push import SaveDuringPush
from basstler_testing.scratch_repository import (
    GitHook,
    ScratchRepository,
    write_scratch_git_settings,
)

from .test_save_plan import DatasetPlan
from basstler.text_file import TextFile

TOKEN = "a-token-of-no-known-shape"
"""
A credential only its place in a URL tells apart from other text.
"""

ADDRESS = "notes.example"
"""
What stays of the URL the refusal names.
"""


@dataclass(frozen=True, kw_only=True)
class PushingScript:
    """
    A script that pushes to the personal-notes branch, and what makes it push.
    """

    location: PluginLocation | PlanPluginLocation
    """
    The script.
    """

    arguments: tuple[str, ...] = ()
    """
    Its arguments.
    """

    creates_the_branch: bool = False
    """
    Whether it runs only while the notes branch does not exist.
    """

    @property
    def script_name(self) -> str:
        """
        :return: The script's file name.
        """
        return self.location.name


PUSHING_SCRIPTS = (
    PushingScript(location=PluginLocation.PERSONAL_NOTES_SAVING_SCRIPT),
    PushingScript(location=PluginLocation.PULL_REQUEST_PROGRESS_SAVING_SCRIPT),
    PushingScript(
        location=PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT,
        arguments=(
            "--source",
            "README.md",
            "--destination",
            "a-file",
            "--message",
            "Write it",
        ),
    ),
    PushingScript(
        location=PlanPluginLocation.PLAN_SAVING_SCRIPT,
        arguments=(
            DatasetPlan.IDENTIFIER,
            "--manifest",
            str(DatasetLocation.PLAN.value),
            "--roadmap",
            str(DatasetLocation.ROADMAP.value),
        ),
    ),
    PushingScript(
        location=PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT,
        creates_the_branch=True,
    ),
)
"""
Every script that pushes to the notes branch.
"""


@pytest.fixture
def pushing_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying every pushing script, with something for each to save.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        *(script.script_name for script in PUSHING_SCRIPTS),
    )
    scratch_repository.install_package()
    scratch_repository.replace_package_module(
        module=basstler.github, stand_in=DatasetLocation.PULL_REQUEST_SOURCE_RECORDING
    )
    scratch_repository.write(relative_path="README.md", content="scratch repo\n")
    scratch_repository.commit_everything(message="initial commit")
    scratch_repository.write(
        relative_path=PersonalNotesPath.LOCAL_INSTRUCTIONS,
        content=ClaudeLocalSection.PERSONAL_NOTES.around(content="notes\n")
        + ClaudeLocalSection.PULL_REQUEST_PROGRESS.around(content="- Next: a step.\n"),
    )
    scratch_repository.serve_origin_as(clone_url=dataset_plan_repository().clone_url)
    return scratch_repository


def refuse_every_push(repository: ScratchRepository, message: str) -> None:
    """
    :param repository: The repository whose notes remote is to refuse every push.
    :param message: What the refusal says.
    """
    remote = repository.notes_remote_path
    shutil.copy(DatasetLocation.MESSAGE_REFUSING_HOOK, remote / "hooks" / "pre-receive")
    repository.run_git(
        GitSubcommand.CONFIGURATION, "refusal.message", message, cwd=remote
    )


@pytest.mark.parametrize(
    "script", PUSHING_SCRIPTS, ids=lambda script: script.script_name
)
def test_a_refused_push_fails_the_script_and_is_shown_without_a_credential(
    pushing_repository: ScratchRepository, script: PushingScript
):
    """
    What the remote answered is printed with its address alone, and the script fails.
    """
    if not script.creates_the_branch:
        pushing_repository.publish_notes_branch(
            files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
        )
    pushing_repository.serve_notes_remote_as(
        clone_url=f"https://user:{TOKEN}@{ADDRESS}/a/notes"
    )
    refuse_every_push(pushing_repository, f"refused by 'https://{TOKEN}@{ADDRESS}'")

    result = pushing_repository.run_hook_script(
        *script.arguments, script_name=script.script_name
    )

    assert result.returncode == 1
    assert f"refused by 'https://***@{ADDRESS}'" in result.stderr
    assert TOKEN not in result.stdout + result.stderr


# %% pushes another writer got ahead of


def run_while(
    repository: ScratchRepository,
    *arguments: str,
    script_name: str,
    worktree: Path,
    command: str,
) -> subprocess.CompletedProcess[str]:
    """
    Run a saving script while git runs a command between its fetch and its first push.
    The saves after it run without that command.

    :param repository: The repository the script saves from.
    :param arguments: The script's arguments.
    :param script_name: The script's file name.
    :param worktree: Where git runs the command.
    :param command: The git command.
    :return: The finished script.
    """
    repository.install_git_hook(
        hook=GitHook.PRE_PUSH, script=DatasetLocation.MEANWHILE_HOOK
    )
    return repository.run_hook_script(
        *arguments,
        script_name=script_name,
        **{
            MeanwhileHookVariable.WORKTREE: worktree.as_posix(),
            MeanwhileHookVariable.COMMAND: command,
        },
    )


def run_while_another_writer_saves(
    repository: ScratchRepository,
    *arguments: str,
    script_name: str,
    saved_path: PurePosixPath,
    content: str | None,
) -> subprocess.CompletedProcess[str]:
    """
    Run a saving script while another writer pushes between its fetch and its push.

    :param repository: The repository the script saves from.
    :param arguments: The script's arguments.
    :param script_name: The script's file name.
    :param saved_path: The file of the notes branch the other writer changes.
    :param content: What it writes there, nothing where it removes the file.
    :return: The finished script.
    """
    writer = repository.clone_notes_branch(
        destination=repository.project_root.parent / "writer"
    )
    write_scratch_git_settings(writer)
    file = writer / saved_path
    if content is None:
        file.unlink()
    else:
        file.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=file).write(text=content)
    repository.run_git(
        GitSubcommand.ADD, GitOption.ALL_CHANGES, GitOption.FORCE, cwd=writer
    )
    repository.run_git(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.MESSAGE,
        "Save meanwhile",
        cwd=writer,
    )
    return run_while(
        repository,
        *arguments,
        script_name=script_name,
        worktree=writer,
        command=f"{RemoteSubcommand.PUSH} {GitOption.QUIET} {RemoteName.ORIGIN} {SymbolicReference.HEAD}",
    )


SAVING_SCRIPTS = pytest.mark.parametrize(
    "script",
    [script for script in PUSHING_SCRIPTS if not script.creates_the_branch],
    ids=lambda script: script.script_name,
)
"""
Runs a test for every script that saves to a notes branch there is.
"""


@pytest.fixture
def saving_repository(pushing_repository: ScratchRepository) -> ScratchRepository:
    """
    A pushing repository whose notes branch exists.
    """
    pushing_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    pushing_repository.resolve_notes_remote_to()
    return pushing_repository


@pytest.mark.parametrize(
    "script",
    [
        script
        for script in PUSHING_SCRIPTS
        if script.location
        in (
            PluginLocation.PERSONAL_NOTES_WRITER_SCRIPT,
            PlanPluginLocation.PLAN_SAVING_SCRIPT,
        )
    ],
    ids=lambda script: script.script_name,
)
def test_a_save_goes_onto_what_another_writer_pushed_meanwhile(
    saving_repository: ScratchRepository, script: PushingScript
):
    """
    A save is made again onto another writer's save of another file.
    """
    their_file = PurePosixPath("their-file")
    before = published_paths(saving_repository)

    result = run_while_another_writer_saves(
        saving_repository,
        *script.arguments,
        script_name=script.script_name,
        saved_path=their_file,
        content="theirs\n",
    )

    assert result.returncode == 0, result.stderr
    assert before | {str(their_file)} < published_paths(saving_repository)


@SAVING_SCRIPTS
def test_a_push_that_went_through_without_an_answer_is_a_save(
    saving_repository: ScratchRepository, script: PushingScript
):
    """
    The push fails for git, though the notes branch holds what it pushed.
    """
    before = published_paths(saving_repository)

    result = run_while(
        saving_repository,
        *script.arguments,
        script_name=script.script_name,
        worktree=Path(),
        command=f"{RemoteSubcommand.PUSH} {GitOption.QUIET} {GitOption.NO_VERIFY} "
        f"{saving_repository.notes_remote_path.as_posix()} "
        f"{SymbolicReference.HEAD}:{ScratchBranch.PERSONAL_NOTES}",
    )

    assert result.returncode == 0, result.stderr
    assert "No changes" not in result.stdout
    assert before < published_paths(saving_repository)


@pytest.mark.parametrize("meanwhile", SaveDuringPush)
@SAVING_SCRIPTS
def test_a_save_the_branch_holds_says_whether_its_own_push_brought_it(
    saving_repository: ScratchRepository,
    script: PushingScript,
    meanwhile: SaveDuringPush,
):
    """
    Another writer's save on top of it, or of the same content, is never taken for a
    version that keeps this one out.
    """
    result = run_while(
        saving_repository,
        *script.arguments,
        script_name=script.script_name,
        worktree=Path(),
        command=meanwhile.command_pushing_it(repository=saving_repository),
    )

    assert result.returncode == 0, result.stderr
    assert "Nothing was saved" not in result.stderr
    assert ("The push went through all the same" in result.stderr) == (
        meanwhile is not SaveDuringPush.THE_SAME_CONTENT
    )


@pytest.mark.parametrize("meanwhile", SaveDuringPush)
def test_a_save_the_branch_holds_is_not_given_up_at_the_last_attempt(
    saving_repository: ScratchRepository, meanwhile: SaveDuringPush
):
    """
    The branch is looked at before the attempts are.
    """
    (script,) = [
        script
        for script in PUSHING_SCRIPTS
        if script.location is PlanPluginLocation.PLAN_SAVING_SCRIPT
    ]

    result = run_while(
        saving_repository,
        *script.arguments,
        PlanSavingOption.ATTEMPTS,
        "1",
        script_name=script.script_name,
        worktree=Path(),
        command=meanwhile.command_pushing_it(repository=saving_repository),
    )

    assert result.returncode == 0, result.stderr


@SAVING_SCRIPTS
def test_a_save_cut_off_from_the_notes_repository_does_not_say_nothing_was_saved(
    saving_repository: ScratchRepository, script: PushingScript
):
    """
    The push may have arrived, and nobody can look.
    """
    remote = saving_repository.notes_remote_path

    result = run_while(
        saving_repository,
        *script.arguments,
        script_name=script.script_name,
        worktree=remote,
        command="config core.repositoryFormatVersion 99",
    )

    assert result.returncode == 1
    assert "Nothing was saved" not in result.stderr


# %% pushes refused although nobody got ahead


def refuse_first_pushes(repository: ScratchRepository, *, refusals: int) -> None:
    """
    :param repository: The repository whose notes remote is to refuse pushes.
    :param refusals: How many it refuses before it takes one.
    """
    remote = repository.notes_remote_path
    shutil.copy(DatasetLocation.PASSING_REFUSAL_HOOK, remote / "hooks" / "pre-receive")
    repository.run_git(
        GitSubcommand.CONFIGURATION, "refusal.remaining", str(refusals), cwd=remote
    )


def save_attempts(repository: ScratchRepository) -> int:
    """
    :return: How many pushes a save makes before it gives up.
    """
    return int(
        repository.configuration_value(
            variable_name=ConfigurationVariable.SAVE_ATTEMPTS
        )
    )


@SAVING_SCRIPTS
def test_a_save_outlasts_a_refusal_that_passes(
    saving_repository: ScratchRepository, script: PushingScript
):
    """
    A push refused until the last attempt is saved with that attempt.
    """
    before = published_paths(saving_repository)
    refuse_first_pushes(
        saving_repository, refusals=save_attempts(saving_repository) - 1
    )

    result = saving_repository.run_hook_script(
        *script.arguments, script_name=script.script_name
    )

    assert result.returncode == 0, result.stderr
    assert before < published_paths(saving_repository)


@SAVING_SCRIPTS
def test_a_save_ends_at_a_refusal_that_lasts(
    saving_repository: ScratchRepository, script: PushingScript
):
    """
    A save stops after its attempts, and saves nothing.
    """
    before = published_paths(saving_repository)
    refuse_first_pushes(saving_repository, refusals=save_attempts(saving_repository))

    result = saving_repository.run_hook_script(
        *script.arguments, script_name=script.script_name
    )

    assert result.returncode == 1
    assert published_paths(saving_repository) == before


# %% files the clone ignores


def published_paths(repository: ScratchRepository) -> set[str]:
    """
    :return: The path of every file on the notes branch, none while there is no branch.
    """
    listing = repository.run_git_allowing_failure(
        GitSubcommand.LIST_TREE,
        GitOption.RECURSIVE,
        GitOption.NAME_ONLY,
        ScratchBranch.PERSONAL_NOTES,
        cwd=repository.notes_remote_path,
    )
    return set(listing.stdout.splitlines())


@pytest.mark.parametrize(
    "script", PUSHING_SCRIPTS, ids=lambda script: script.script_name
)
def test_a_script_saves_a_new_file_the_clone_ignores(
    pushing_repository: ScratchRepository, script: PushingScript
):
    """
    A person who keeps ``.claude`` out of their commits still wants their notes saved.
    """
    if not script.creates_the_branch:
        pushing_repository.publish_notes_branch(
            files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
        )
    pushing_repository.resolve_notes_remote_to()
    pushing_repository.ignore_every_file()
    before = published_paths(pushing_repository)

    result = pushing_repository.run_hook_script(
        *script.arguments, script_name=script.script_name
    )

    assert result.returncode == 0, result.stderr
    assert before < published_paths(pushing_repository)


# %% every message of the scripts

RAW_REMOTES = (
    "${NOTES_REMOTE}",
    "${ACTIVE_NOTES_REMOTE}",
    "${UPSTREAM_REMOTE}",
    "${upstream_remote}",
    "${NOTES_REPOSITORY_POINTED}",
)
"""
The variables holding a remote as configured, credential included.
"""


def statements(script: Path) -> list[str]:
    """
    :param script: A shell script.
    :return: Its lines, each joined with those it continues on, without comments.
    """
    text = TextFile(path=script).read().replace("\\\n", " ")
    return [line for line in text.splitlines() if not line.lstrip().startswith("#")]


def shows_a_raw_remote(statement: str) -> bool:
    """
    :param statement: One statement of a script, or one line of a text it prints.
    :return: Whether it shows a remote without leaving its credential out: quoted in a
        message, or passed to what prints one.
    """
    if "remote_without_credentials" in statement or "> " in statement:
        return False
    printing = any(
        word in statement for word in ("echo ", "printf ", "report ", "_line_")
    )
    return any(
        f"'{remote}'" in statement or (printing and remote in statement)
        for remote in RAW_REMOTES
    )


@pytest.mark.parametrize(
    ("statement", "shown"),
    [
        ("echo \"Saved to '${NOTES_REMOTE}'.\"", True),
        ("on remote '${ACTIVE_NOTES_REMOTE}' by session-start.sh.", True),
        ('LINE="$(notes_line_read "${NOTES_REPOSITORY_POINTED}")"', True),
        ('echo "$(remote_without_credentials "${NOTES_REMOTE}")"', False),
        ("echo \"Saved to '${SHOWN_NOTES_REMOTE}'.\"", False),
        ('git fetch --quiet "${NOTES_REMOTE}"', False),
    ],
)
def test_a_statement_showing_a_remote_as_configured_is_told(
    statement: str, shown: bool
):
    """A statement showing a remote as configured is told."""
    assert shows_a_raw_remote(statement) is shown


@pytest.mark.parametrize(
    "script",
    sorted(RepositoryLocation.HOOKS.value.glob("*.sh")),
    ids=lambda script: script.name,
)
def test_no_script_shows_a_remote_as_configured(script: Path):
    """
    Every message names a remote through ``remote_without_credentials``, and every push
    goes through ``push_notes_branch``.
    """
    found = statements(script)

    assert [statement for statement in found if shows_a_raw_remote(statement)] == []
    assert [
        statement
        for statement in found
        if "git " in statement
        and " push " in statement
        and "text_without_credentials" not in statement
    ] == []


def test_a_remote_is_shown_with_its_ssh_user_and_without_a_credential(
    pushing_repository: ScratchRepository,
):
    """
    Both on one line, each is told apart.
    """
    shown = pushing_repository.configuration_output(
        command="remote_without_credentials "
        f"'ssh://git@{ADDRESS}/a/b https://{TOKEN}@{ADDRESS}/a/b'"
    )

    assert shown.strip() == f"ssh://git@{ADDRESS}/a/b https://***@{ADDRESS}/a/b"


def test_a_remote_with_more_than_the_ssh_user_before_its_host_shows_the_host_alone(
    pushing_repository: ScratchRepository,
):
    """
    Only the user name on its own is the same for everybody.
    """
    shown = pushing_repository.configuration_output(
        command="remote_without_credentials "
        f"'ssh://git@{ADDRESS}/a/b@v1 https://git@{TOKEN}@{ADDRESS}/a/b'"
    )

    assert shown.strip() == f"ssh://git@{ADDRESS}/a/b@v1 https://***@{ADDRESS}/a/b"


def test_a_remote_keeps_its_query(pushing_repository: ScratchRepository):
    """
    A link GitHub answers a refused push with opens only whole.
    """
    remote = f"https://{ADDRESS}/a/b?format=simple"

    shown = pushing_repository.configuration_output(
        command=f"remote_without_credentials '{remote}'"
    )

    assert shown.strip() == remote


# %% the project's hooks


@pytest.mark.parametrize(
    "script", PUSHING_SCRIPTS, ids=lambda script: script.script_name
)
def test_a_checkout_hook_of_the_project_does_not_stop_a_script(
    pushing_repository: ScratchRepository, script: PushingScript
):
    """
    The notes branch carries none of the files such a hook works on.
    """
    if not script.creates_the_branch:
        pushing_repository.publish_notes_branch(
            files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
        )
    pushing_repository.resolve_notes_remote_to()
    pushing_repository.fail_after_every_checkout()

    result = pushing_repository.run_hook_script(
        *script.arguments, script_name=script.script_name
    )

    assert result.returncode == 0, result.stderr
