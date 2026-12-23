"""
Tests of every script pushing to the personal-notes branch, run against a local bare
repository: what it prints and returns when the push is refused, and what in the
clone does not stop it.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

import basstler.github
from basstler.locations import PluginLocation, ProjectLocation
from basstler.plan.locations import PlanPluginLocation
from basstler_testing.constants.notes import ClaudeLocalSection, ScratchBranch
from basstler_testing.constants.paths import (
    DatasetLocation,
    PersonalNotesPath,
    RepositoryLocation,
)
from basstler_testing.fixture_plans import dataset_plan_repository
from basstler_testing.scratch_repository import ScratchRepository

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
    repository.run_git("config", "refusal.message", message, cwd=remote)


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


# %% files the clone ignores


def published_paths(repository: ScratchRepository) -> set[str]:
    """
    :return: The path of every file on the notes branch, none while there is no branch.
    """
    listing = repository.run_git_allowing_failure(
        "ls-tree",
        "-r",
        "--name-only",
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


@pytest.mark.parametrize(
    "script", PUSHING_SCRIPTS[:3], ids=lambda script: script.script_name
)
def test_a_save_the_projects_push_hook_refuses_names_that_hook(
    pushing_repository: ScratchRepository, script: PushingScript
):
    """
    The hook's own message is shown, and what was to be saved stays where it is.
    """
    pushing_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    pushing_repository.resolve_notes_remote_to()
    local_instructions = TextFile(
        path=pushing_repository.project_root / PersonalNotesPath.LOCAL_INSTRUCTIONS
    )
    written = local_instructions.read()
    hook_name, hook_message = "pre-push", "run the project's checks first"
    shutil.copy(
        DatasetLocation.MESSAGE_REFUSING_HOOK,
        pushing_repository.project_root / ".git" / "hooks" / hook_name,
    )
    pushing_repository.run_git("config", "refusal.message", hook_message)

    result = pushing_repository.run_hook_script(
        *script.arguments, script_name=script.script_name
    )

    assert result.returncode == 1
    assert hook_message in result.stderr.splitlines()
    assert hook_name in result.stderr
    assert local_instructions.read() == written
