"""
Tests of the repository the shell configuration reads from a remote.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.github.repository import Repository
from basstler.locations import PluginLocation, ProjectLocation
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.shell_configuration import (
    NotesSourceReference,
    ShellConfigurationFunction,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.scratch_repository import ScratchRepository

UNNAMED = "${UNNAMED_REPOSITORY}"
"""
The variable holding what stands for a remote naming no repository.
"""

NAMING_URLS = (
    "https://github.com/owner/project",
    "https://github.com/owner/project.git",
    "https://github.com/owner/project/",
    "https://github.com/owner/project.git/",
    "https://user:a-made-up-token@github.com/owner/project/",
    "http://local_proxy@127.0.0.1:40000/git/owner/project",
    "ssh://git@github.com/owner/project.git",
    "git@github.com:owner/project.git",
)
"""
Every form of a remote naming ``owner/project``.
"""

UNNAMING_URLS = (
    "https://github.com/project",
    "https://github.com/project/",
    "https://user:a-made-up-token@github.com/project",
    "https://a-made-up-token@github.com/project.git",
    "https://a-made-up-token@github.com",
    "git@notes.example:project.git",
)
"""
Remotes naming no ``owner/repo``.
"""


@pytest.fixture
def configured_repository(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    A scratch repository carrying the shell configuration.
    """
    scratch_repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name
    )
    return scratch_repository


def repository_name(repository: ScratchRepository, remote: str) -> str:
    """
    :param repository: The scratch repository.
    :param remote: A remote's name or URL.
    :return: The repository the shell configuration reads from it.
    """
    return repository.configuration_output(
        command=f"{ShellConfigurationFunction.REPOSITORY_NAME} '{remote}'"
    ).strip()


@pytest.mark.parametrize("url", NAMING_URLS)
def test_the_owner_and_name_are_read_whatever_the_url_s_form(
    configured_repository: ScratchRepository, url: str
):
    """The owner and name are read whatever the url s form."""
    assert repository_name(configured_repository, url) == "owner/project"


@pytest.mark.parametrize("url", UNNAMING_URLS)
def test_a_url_naming_no_owner_and_name_is_never_printed(
    configured_repository: ScratchRepository, url: str
):
    """A url naming no owner and name is never printed."""
    assert repository_name(configured_repository, url) == (
        configured_repository.configuration_output(command=f'echo "{UNNAMED}"').strip()
    )


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        ("https://github.com/owner/project", "git@github.com:Owner/Project.git", True),
        ("https://github.com/owner/project", "https://github.com/owner/notes", False),
        ("git@notes.example:notes.git", "git@notes.example:project.git", False),
        ("git@notes.example:notes.git", "git@notes.example:notes.git", True),
    ],
)
def test_two_remotes_naming_no_repository_are_the_same_only_by_their_url(
    configured_repository: ScratchRepository, first: str, second: str, same: bool
):
    """Two remotes naming no repository are the same only by their url."""
    answer = configured_repository.configuration_output(
        command=f"are_the_same_repository '{first}' '{second}' && echo same || echo different"
    )

    assert (answer.strip() == "same") is same


def test_a_notes_remote_naming_no_repository_has_no_page_on_the_plan_site(
    configured_repository: ScratchRepository,
):
    """
    No address is made up from the remote's URL.
    """
    hub = PlanHub(
        registry=Repository(owner="owner", name="registry").full_name,
        site_url=SiteSampleText.SITE_URL.value,
    )
    configured_repository.write(relative_path="README.md", content="scratch repo\n")
    configured_repository.commit_everything(message="initial commit")
    configured_repository.publish_notes_branch(
        files={
            ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n",
            SiteProjectLocation.PLAN_HUB: hub.to_text(),
        }
    )
    configured_repository.serve_notes_remote_as(
        clone_url="https://a-made-up-token@notes.example/notes"
    )

    answer = configured_repository.configuration_output(
        command=f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} && "
        f"{ShellConfigurationFunction.PLAN_SITE_PAGE_URL} || echo none"
    )

    assert answer.strip() == "none"


@pytest.mark.parametrize(
    "configured_exists_at_each_fetch",
    [(True,), (False,), (False, True), (True, False)],
    ids=["configured", "fallback", "configured again", "fallback since"],
)
def test_the_package_names_the_remote_the_hooks_fetched_the_notes_from(
    configured_repository: ScratchRepository,
    configured_exists_at_each_fetch: tuple[bool, ...],
):
    """
    The hooks fall back to the current branch's upstream remote, and the package reads
    their notes without fetching them again.
    """
    repository = configured_repository
    repository.write(relative_path="README.md", content="scratch repo\n")
    repository.commit_everything(message="initial commit")
    repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    repository.track_notes_on_fork()
    for fetch_number, configured_exists in enumerate(configured_exists_at_each_fetch):
        RemoteBranch(
            repository=Remote(
                git=GitCommandRunner(working_directory=repository.project_root),
                location="fork",
            ),
            name=ScratchBranch.PERSONAL_NOTES,
        ).write(files={"a-note.md": f"note {fetch_number}"}, message="Add a note")
        repository.resolve_notes_remote_to(
            remote=None if configured_exists else Path("no-such-remote")
        )
        served = repository.configuration_output(
            command=f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} && "
            'printf "%s" "${ACTIVE_NOTES_REMOTE}"'
        )
    repository.run_git(
        GitSubcommand.REMOTE, RemoteAction.SET_URL, "fork", "no-such-remote"
    )

    assert (served == "fork") is not configured_exists
    assert (
        PersonalNotesBranch(
            location=PersonalNotesLocation.resolve(
                project_root=repository.project_root, environment={}
            ),
            git=GitCommandRunner(working_directory=repository.project_root),
        ).serving_remote()
        == served
    )


def test_the_hooks_take_the_notes_from_a_remote_that_cannot_be_kept(
    configured_repository: ScratchRepository,
):
    """
    The upstream has the branch too, and is no fallback for a fetch that worked: a save
    pushes to the remote the notes came from.
    """
    repository = configured_repository
    repository.write(relative_path="README.md", content="scratch repo\n")
    repository.commit_everything(message="initial commit")
    repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    repository.track_notes_on_fork()
    repository.resolve_notes_remote_to()
    repository.lock_reference(reference=NotesSourceReference.CONFIGURED_REMOTE)

    assert repository.configuration_output(
        command=f"{ShellConfigurationFunction.FETCH_PERSONAL_NOTES_BRANCH} && "
        'printf "%s" "${ACTIVE_NOTES_REMOTE}"'
    ) == str(repository.notes_remote_path)
