"""
Tests for running git where nobody is there to answer what it or its helpers ask.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.password_wanting_server import PasswordWantingServer
from basstler_testing.password_window import PasswordWindow

# %% what wants a password


@pytest.fixture
def address_wanting_a_password() -> Iterator[str]:
    """
    The address of a repository on this computer that wants a password.
    """
    with PasswordWantingServer.answering() as server:
        yield f"{server.address}/bakery/recipes.git"


@pytest.fixture
def window(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PasswordWindow:
    """
    Where git asks for a password.
    """
    return PasswordWindow.put_in_place(folder=tmp_path, monkeypatch=monkeypatch)


@pytest.fixture
def unattended(tmp_path: Path) -> GitCommandRunner:
    """
    Runs git in an empty folder, with nobody there to answer it.
    """
    return GitCommandRunner(working_directory=tmp_path, is_attended=False)


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_git_asks_nobody_for_a_password_and_says_what_it_lacked(
    address_wanting_a_password: str,
    window: PasswordWindow,
    unattended: GitCommandRunner,
):
    """
    Neither in a window nor in the terminal.
    """
    listing = unattended.attempt("ls-remote", address_wanting_a_password)

    assert not listing.succeeded
    assert "terminal prompts disabled" in listing.error_output
    assert not window.was_opened


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_git_asks_where_somebody_is_there(
    address_wanting_a_password: str,
    window: PasswordWindow,
    unattended: GitCommandRunner,
):
    """
    As without the setting.
    """
    attended = replace(unattended, is_attended=True)

    attended.attempt("ls-remote", address_wanting_a_password)

    assert window.was_opened


# %% programs git starts


@pytest.fixture
def typed_words(tmp_path: Path) -> Iterator[str]:
    """
    What this process can read from its input meanwhile.
    """
    words = "baker"
    typed = tmp_path / "typed"
    TextFile(path=typed).write(text=words)
    own_input = os.dup(0)
    with typed.open("rb") as file:
        os.dup2(file.fileno(), 0)
    yield words
    os.dup2(own_input, 0)
    os.close(own_input)


@pytest.mark.parametrize("is_attended", [True, False])
def test_a_program_git_starts_has_an_input_only_where_somebody_is_there(
    unattended: GitCommandRunner, typed_words: str, is_attended: bool
):
    """
    Whatever program it is, such as one that connects.
    """
    git = replace(unattended, is_attended=is_attended)

    assert git.run("-c", "alias.read=!cat", "read") == (
        typed_words if is_attended else ""
    )


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no sessions")
def test_a_program_git_starts_has_no_terminal_where_nobody_is_there(
    unattended: GitCommandRunner,
):
    """
    A session of its own has none, so the program cannot open this one's.
    """
    alias = f"alias.session=!'{sys.executable}' -c 'import os; print(os.getsid(0))'"

    assert unattended.run("-c", alias, "session") != str(os.getsid(0))


@pytest.mark.parametrize(
    "command", ["ssh -4", "env A=1 ssh", "A=1 ssh", "plink", "ssh 'open", "  "]
)
def test_the_way_to_connect_over_ssh_stays_the_users(
    unattended: GitCommandRunner, monkeypatch: pytest.MonkeyPatch, command: str
):
    """
    However it is written.
    """
    monkeypatch.setenv("GIT_SSH_COMMAND", command)
    echo = 'alias.ssh=!echo "[$GIT_SSH_COMMAND]"'

    assert unattended.run("-c", echo, "ssh") == f"[{command}]"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no sessions")
def test_an_unattended_command_ends_with_what_interrupts_its_program(
    unattended: GitCommandRunner, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Ctrl-C reaches only this program's own session.
    """
    started = []
    interrupt = KeyboardInterrupt()

    def interrupted(process: subprocess.Popen[str]) -> tuple[str, str]:
        """
        :param process: The command, which would run for a minute.
        :raises KeyboardInterrupt: The first time; what stops the command waits too.
        """
        started.append(process)
        monkeypatch.undo()
        raise interrupt

    monkeypatch.setattr(subprocess.Popen, "communicate", interrupted)

    with pytest.raises(KeyboardInterrupt):
        unattended.run("-c", "alias.wait=!sleep 60", "wait")

    [process] = started
    assert process.wait(timeout=10) != 0
