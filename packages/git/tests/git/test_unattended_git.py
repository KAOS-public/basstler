"""
Tests for running git where nobody is there to answer what it or its helpers ask.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.text_file import TextFile
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.password_wanting_server import PasswordWantingServer

# %% what wants a password


@pytest.fixture
def address_wanting_a_password() -> Iterator[str]:
    """
    The address of a repository on this computer that wants a password.
    """
    with PasswordWantingServer.answering() as server:
        yield f"{server.address}/bakery/recipes.git"


@pytest.fixture
def asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    The file that exists once a window asking for a password was opened.
    """
    asked = tmp_path / "asked"
    window = tmp_path / "window"
    TextFile(path=window).write(text=f"#!/bin/sh\ntouch '{asked}'\necho baker\n")
    window.chmod(0o755)
    monkeypatch.setenv(GitVariable.ASKPASS, window.as_posix())
    return asked


@pytest.fixture
def unattended(tmp_path: Path) -> GitCommandRunner:
    """
    Runs git in an empty folder, with nobody there to answer it.
    """
    return GitCommandRunner(working_directory=tmp_path, is_attended=False)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_git_asks_nobody_for_a_password_and_says_what_it_lacked(
    address_wanting_a_password: str, asked: Path, unattended: GitCommandRunner
):
    """
    Neither in a window nor in the terminal.
    """
    listing = unattended.attempt("ls-remote", address_wanting_a_password)

    assert not listing.succeeded
    assert "terminal prompts disabled" in listing.error_output
    assert not asked.exists()


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_git_asks_where_somebody_is_there(
    address_wanting_a_password: str, asked: Path, unattended: GitCommandRunner
):
    """
    As without the setting.
    """
    attended = replace(unattended, is_attended=True)

    attended.attempt("ls-remote", address_wanting_a_password)

    assert asked.exists()


# %% ssh


@pytest.mark.parametrize(
    ("configured", "used"),
    [
        (None, "ssh -o BatchMode=yes"),
        ("ssh -i ~/.ssh/bakery", "ssh -i ~/.ssh/bakery -o BatchMode=yes"),
        (
            "'C:/Program Files/ssh.exe' -4",
            "'C:/Program Files/ssh.exe' -4 -o BatchMode=yes",
        ),
        ("plink -P 22", ""),
    ],
)
def test_ssh_is_told_to_ask_nothing_and_keeps_its_own_options(
    unattended: GitCommandRunner,
    monkeypatch: pytest.MonkeyPatch,
    configured: str | None,
    used: str,
):
    """
    Another program than OpenSSH does not know the option, so it is left alone.
    """
    monkeypatch.delenv(GitVariable.SSH_COMMAND, raising=False)
    monkeypatch.delenv(GitVariable.SSH_PROGRAM, raising=False)
    attended = replace(unattended, is_attended=True)
    attended.run("init")
    if configured is not None:
        attended.run("config", "core.sshCommand", configured)

    assert unattended.run("-c", 'alias.ssh=!echo "$GIT_SSH_COMMAND"', "ssh") == used


def test_an_ssh_program_of_the_environment_is_left_alone(
    unattended: GitCommandRunner, monkeypatch: pytest.MonkeyPatch
):
    """
    A command would take its place.
    """
    monkeypatch.delenv(GitVariable.SSH_COMMAND, raising=False)
    monkeypatch.setenv(GitVariable.SSH_PROGRAM, "plink")

    assert unattended.run("-c", 'alias.ssh=!echo "$GIT_SSH_COMMAND"', "ssh") == ""
    assert GitVariable.SSH_COMMAND not in os.environ
