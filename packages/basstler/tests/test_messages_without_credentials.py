"""
Every message naming the notes remote or a fork's remote as configured shows a URL
without the credential it holds.
"""

from __future__ import annotations

import importlib
import inspect
from dataclasses import fields, is_dataclass
from pathlib import Path

import pytest
from krrood.exceptions import DataclassException

from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import SetupCheckExitCode
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.repository import Repository
from basstler.git.exceptions import NotesBranchMissingError
from basstler.personal_notes.exceptions import (
    NotesNotStoredError,
    NotesPushUnconfirmedError,
    NotesRepositoryNotReachedError,
    PointerNotFollowedError,
    PointerToNoOtherRepositoryError,
)
from basstler.personal_notes.progress_notes import UnreadableRemoteError
from basstler.plan.exceptions import OriginNamesNoRepository
from basstler.plan.item_bootstrap.exceptions import BranchAlreadyPublishedError
from basstler.plan_site.exceptions import (
    NotesRepositoryUnresolvedError,
    PublicationPushRefusedError,
)
from basstler.plugin_root import PluginRoot
from basstler.setup.personal_notes import (
    PersonalNotesSetup,
    SetupOption,
    SetupRequest,
)
from basstler.setup.report import SetupReport
from basstler.upstream_reviews.exceptions import ActionNotInstalled, MirrorNotInstalled
from basstler_testing.constants.paths import RepositoryLocation

from .whole_package import whole_package_modules

TOKEN = "a-token-of-no-known-shape"
"""
A credential only its place in a URL tells apart from other text.
"""

ADDRESS = "github.com/owner/notes"
"""
What stays of the remote's URL.
"""

REMOTE = f"https://user:{TOKEN}@{ADDRESS}"
"""
A remote configured as a URL holding a credential.
"""


@pytest.mark.parametrize(
    "error",
    [
        UnreadableRemoteError(remote=REMOTE),
        NotesBranchMissingError(branch="notes", attempted_remotes=(REMOTE,)),
        OriginNamesNoRepository(origin_url=REMOTE),
        BranchAlreadyPublishedError(branch="work", remote=REMOTE),
        ActionNotInstalled(remote=REMOTE),
        MirrorNotInstalled(remote=REMOTE),
        NotesRepositoryUnresolvedError(notes_remote=REMOTE),
        NotesRepositoryNotReachedError(remote=REMOTE),
        NotesNotStoredError(remote=REMOTE, git_directory=Path(".git")),
        NotesPushUnconfirmedError(
            branch="notes", remote=REMOTE, commit=GitCommit(object_hash="a-commit")
        ),
        PointerNotFollowedError(remote=REMOTE),
        PointerToNoOtherRepositoryError(remote=REMOTE),
        PublicationPushRefusedError(
            status=1,
            detail="refused",
            arguments=(RemoteSubcommand.PUSH, REMOTE),
            notes_remote=REMOTE,
            notes_repository=Repository(owner="owner", name="notes"),
        ),
    ],
    ids=lambda error: type(error).__name__,
)
def test_an_error_names_the_remote_without_its_credential(error: Exception):
    """
    The message and its suggestion keep the address and leave the token out.
    """
    assert ADDRESS in str(error)
    assert TOKEN not in str(error)


def errors_naming_a_remote() -> list[type[DataclassException]]:
    """
    :return: Every error of the package with a field for a remote as configured, which
        may be a URL.
    """
    for module in whole_package_modules():
        importlib.import_module(module.import_path)
    found: set[type[DataclassException]] = set()
    pending = list(DataclassException.__subclasses__())
    while pending:
        error = pending.pop()
        pending.extend(error.__subclasses__())
        found.add(error)
    return [
        error
        for error in found
        if error.__module__.startswith("basstler.")
        and is_dataclass(error)
        and any(
            field.name.endswith(("remote", "remotes", "origin_url"))
            for field in fields(error)
        )
    ]


def test_every_error_naming_a_remote_leaves_its_credential_out():
    """
    An error added with a field for a remote redacts its message as the others do.
    """
    errors = errors_naming_a_remote()

    assert OriginNamesNoRepository in errors
    assert [
        error
        for error in errors
        if CredentialRedaction.__name__ not in inspect.getsource(error)
    ] == []


def test_the_notes_setup_names_the_remote_without_its_credential(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
):
    """
    The setup records the remote as given, and prints it without the token.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    setup = PersonalNotesSetup(
        project_root=tmp_path,
        environment={},
        request=SetupRequest.from_arguments(arguments=[SetupOption.REMOTE, REMOTE]),
        github=None,
        plugin_root=PluginRoot(directory=RepositoryLocation.PLUGIN.value),
    )

    setup.verify_notes_remote_access(
        initial_report=SetupReport(
            exit_code=SetupCheckExitCode.SUCCESS, results={}, repository_results=[]
        )
    )
    setup.point_notes_remote()

    printed = "".join(capfd.readouterr())
    assert REMOTE in git.run(GitSubcommand.CONFIGURATION, GitOption.LIST)
    assert printed.count(ADDRESS) == 2
    assert TOKEN not in printed


def test_a_notes_remote_git_would_not_record_is_named_without_its_credential(
    tmp_path: Path,
):
    """
    Outside a repository git refuses the setting, and the error leaves the token out.
    """
    setup = PersonalNotesSetup(
        project_root=tmp_path,
        environment={},
        request=SetupRequest.from_arguments(arguments=[SetupOption.REMOTE, REMOTE]),
        github=None,
        plugin_root=PluginRoot(directory=RepositoryLocation.PLUGIN.value),
    )

    with pytest.raises(GitCommandFailed) as refusal:
        setup.point_notes_remote()

    assert ADDRESS in str(refusal.value)
    assert TOKEN not in str(refusal.value)
