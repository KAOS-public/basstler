"""
Tests for the kept copies of the repositories whose work is looked at.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from basstler.github.repository import Repository
from basstler.plan_site.work_observation.fetched_repository import FetchedRepository
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.password_wanting_server import PasswordWantingServer
from basstler_testing.password_window import PasswordWindow


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_repository_that_wants_a_password_is_said_to_and_nobody_is_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Nobody watches the build that fetches it.
    """
    window = PasswordWindow.put_in_place(folder=tmp_path, monkeypatch=monkeypatch)

    with PasswordWantingServer.answering() as server:
        fetched = FetchedRepository.open_in(
            folder=tmp_path / "copies",
            repository=Repository(owner="bakery", name="recipes"),
            remote_root=server.address,
        ).fetch()

    assert not fetched.succeeded
    assert "terminal prompts disabled" in fetched.error_output
    assert not window.was_opened
