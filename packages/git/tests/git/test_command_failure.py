"""
Tests for what a failed git command tells the person who has to fix it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.git.command_options import GitOption
from basstler.git.commands import (
    GitCommandFailed,
    GitCommandRunner,
    LostConnectionSign,
    RemoteSubcommand,
)

# %% what the failure suggests


def a_failure_of(*arguments: str) -> GitCommandFailed:
    """
    :param arguments: The git subcommand and its arguments.
    :return: The failure of that command.
    """
    return GitCommandFailed(status=128, detail="it refused", arguments=arguments)


@pytest.mark.parametrize("subcommand", list(RemoteSubcommand))
def test_a_failed_remote_command_suggests_checking_the_remote(
    subcommand: RemoteSubcommand,
):
    """
    A failed remote command suggests checking the remote.
    """
    failure = a_failure_of(subcommand, "origin")

    assert "remote" in failure.suggest_correction()
    assert failure.call in failure.suggest_correction()


def test_a_failed_local_command_suggests_running_it_to_see_why():
    """
    A failed local command suggests running it to see why.
    """
    failure = a_failure_of("for-each-ref", "--merged=upstream/main")

    assert failure.suggest_correction() != a_failure_of("fetch").suggest_correction()
    assert failure.call in failure.suggest_correction()


def test_the_message_names_the_command_its_status_and_what_git_said_then_the_suggestion():
    """
    The message names the command its status and what git said then the suggestion.
    """
    failure = a_failure_of("fetch", "origin")

    assert str(failure) == (
        f"{failure.call} failed with {failure.status}: {failure.detail}\n"
        f"Suggestion: {failure.suggest_correction()}"
    )


# %% credentials


TOKEN = "a-token-of-no-known-shape"
"""
A credential only its place in a URL tells apart from other text.
"""


def test_the_message_shows_no_credential_of_a_remote_given_as_a_url():
    """
    A remote's URL is among the arguments, and git repeats a token given as its user
    name; the message and the command it suggests keep the address alone.
    """
    failure = GitCommandFailed(
        status=128,
        detail=f"could not read Password for 'https://{TOKEN}@github.com'",
        arguments=("fetch", f"https://user:{TOKEN}@github.com/owner/project"),
    )

    assert "github.com/owner/project" in failure.call
    assert TOKEN not in str(failure)


def test_the_suggested_command_runs_with_the_reader_s_own_login():
    """
    The command suggested names the remote with no user, not with a stand-in for one.
    """
    failure = GitCommandFailed(
        status=128,
        detail="",
        arguments=("fetch", f"https://user:{TOKEN}@github.com/owner/project"),
    )

    assert (
        "`git fetch https://github.com/owner/project`" in failure.suggest_correction()
    )


def test_what_git_said_is_kept_without_a_credential(tmp_path: Path):
    """
    Whoever shows a result's error output shows the address in it alone.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run("init", GitOption.QUIET)

    refused = git.attempt("fetch", f"--https://{TOKEN}@github.com/owner/project")

    assert not refused.succeeded
    assert "@github.com/owner/project" in refused.error_output
    assert TOKEN not in refused.error_output


# %% a remote that was not reached


@pytest.mark.parametrize(
    ("error_output", "is_lost"),
    [
        ("Recv failure: Connection reset by peer", True),
        ("Send failure: Connection reset by peer", True),
        ("The requested URL returned error: 403", False),
    ],
)
def test_a_connection_cut_by_the_other_side_is_a_lost_one(
    error_output: str, is_lost: bool
):
    """
    A refusal that came as an answer is none.
    """
    told = f"fatal: unable to access 'https://host.invalid/notes/': {error_output}"

    assert LostConnectionSign.is_in(error_output=told) is is_lost
