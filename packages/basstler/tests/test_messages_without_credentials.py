"""
Every message naming the notes remote or a fork's remote as configured shows a URL
without the credential it holds.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.exit_codes import SetupCheckExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.personal_notes.progress_notes import UnreadableRemoteError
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
        ActionNotInstalled(REMOTE),
        MirrorNotInstalled(REMOTE),
        NotesRepositoryUnresolvedError(REMOTE),
        PublicationPushRefusedError(
            status=1,
            detail="refused",
            arguments=("push", REMOTE),
            notes_remote=REMOTE,
            notes_repository=Repository("owner", "notes"),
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


def test_the_notes_setup_names_the_remote_without_its_credential(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
):
    """
    The setup records the remote as given, and prints it without the token.
    """
    git = GitCommandRunner(tmp_path)
    git.run("init", "--quiet")
    setup = PersonalNotesSetup(
        project_root=tmp_path,
        environment={},
        request=SetupRequest.from_arguments([SetupOption.REMOTE, REMOTE]),
        github=None,
        plugin_root=PluginRoot(RepositoryLocation.PLUGIN.value),
    )

    setup.verify_notes_remote_access(SetupReport(SetupCheckExitCode.SUCCESS, {}, []))
    setup.point_notes_remote()

    printed = "".join(capfd.readouterr())
    assert REMOTE in git.run("config", "--list")
    assert printed.count(ADDRESS) == 2
    assert TOKEN not in printed
