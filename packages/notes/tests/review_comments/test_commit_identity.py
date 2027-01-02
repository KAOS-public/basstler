"""
Tests of whom a save of review comments is committed as, where a session start's save
may come before the clone is given an identity.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.locations import ProjectLocation
from basstler.personal_notes.environment import NotesBasstlerVariable
from basstler.review_comments.notes import ReviewCommentNotes, ReviewCommentWrite
from basstler.setup.environment import GitAuthorVariable
from basstler.text_file import TextFile

from basstler_testing.recorded_hook_start import RecordedHookStart
from basstler_testing.scratch_repository import (
    SCRATCH_IDENTITY,
    GitHook,
    IdentitySample,
    ScratchRepository,
)


@pytest.fixture
def collection() -> ReviewCommentWrite:
    """
    What the tests save.
    """
    return ReviewCommentWrite(collected_at=datetime(2026, 8, 6, 12, tzinfo=UTC))


@pytest.fixture
def fresh_clone(
    notes: ReviewCommentNotes,
    scratch_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> ScratchRepository:
    """
    The clone of :func:`notes`, without an identity of its own in a container with one.
    """
    for name, value in scratch_repository.leave_identity_to_the_computer().items():
        monkeypatch.setenv(name, value)
    assert scratch_repository.latest_notes_commit() == (SCRATCH_IDENTITY,) * 2
    return scratch_repository


# %% the recorded identity


def test_a_save_from_a_fresh_clone_is_committed_as_the_recorded_identity(
    notes: ReviewCommentNotes,
    fresh_clone: ScratchRepository,
    collection: ReviewCommentWrite,
):
    """
    The container's own identity does not count as the person's, and the clone is left
    without one.
    """
    fresh_clone.record_git_identity(identity=IdentitySample.OWNER.value)

    notes.save(write=collection)

    assert fresh_clone.latest_notes_commit() == (IdentitySample.OWNER.value,) * 2
    assert fresh_clone.local_git_identity() is None


def test_the_project_s_pre_push_hook_is_given_no_identity(
    notes: ReviewCommentNotes,
    fresh_clone: ScratchRepository,
    collection: ReviewCommentWrite,
):
    """
    The identity is in force for the commit alone, not for the push and what it starts.
    """
    fresh_clone.record_git_identity(identity=IdentitySample.OWNER.value)
    recorder = RecordedHookStart.install_recorder(
        repository=fresh_clone, hook=GitHook.PRE_PUSH
    )

    notes.save(write=collection)

    assert fresh_clone.latest_notes_commit() == (IdentitySample.OWNER.value,) * 2
    variables = TextFile(path=recorder.variables_file).read()
    assert NotesBasstlerVariable.PUSHING_NOTES in variables
    assert IdentitySample.OWNER.value.email not in variables


# %% an identity the person chose


def test_an_identity_set_in_the_clone_wins(
    notes: ReviewCommentNotes,
    fresh_clone: ScratchRepository,
    collection: ReviewCommentWrite,
):
    """
    The clone's own identity is the person's choice for it.
    """
    fresh_clone.record_git_identity(identity=IdentitySample.OWNER.value)
    for key, value in (
        (GitConfigurationKey.USER_NAME, IdentitySample.CHOSEN.value.name),
        (GitConfigurationKey.USER_EMAIL, IdentitySample.CHOSEN.value.email),
    ):
        fresh_clone.run_git(GitSubcommand.CONFIGURATION, GitOption.LOCAL, key, value)

    notes.save(write=collection)

    assert fresh_clone.latest_notes_commit() == (IdentitySample.CHOSEN.value,) * 2


def test_an_identity_in_the_environment_wins(
    notes: ReviewCommentNotes,
    fresh_clone: ScratchRepository,
    collection: ReviewCommentWrite,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    What the variables name is kept, and the recorded identity commits what they leave.
    """
    fresh_clone.record_git_identity(identity=IdentitySample.OWNER.value)
    monkeypatch.setenv(GitAuthorVariable.NAME, IdentitySample.CHOSEN.value.name)
    monkeypatch.setenv(GitAuthorVariable.EMAIL, IdentitySample.CHOSEN.value.email)

    notes.save(write=collection)

    assert fresh_clone.latest_notes_commit() == (
        IdentitySample.CHOSEN.value,
        IdentitySample.OWNER.value,
    )


# %% nothing to take


def test_a_save_goes_on_where_no_identity_is_recorded(
    notes: ReviewCommentNotes,
    fresh_clone: ScratchRepository,
    collection: ReviewCommentWrite,
):
    """
    Git decides as for any commit.
    """
    notes.save(write=collection)

    assert fresh_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2


def test_a_save_goes_on_where_the_recorded_identity_cannot_be_read(
    notes: ReviewCommentNotes,
    fresh_clone: ScratchRepository,
    collection: ReviewCommentWrite,
):
    """
    A file git cannot parse records no identity, and stops no save.
    """
    fresh_clone.update_notes_branch_file(
        relative_path=ProjectLocation.GIT_IDENTITY, content="[user\n"
    )

    notes.save(write=collection)

    assert fresh_clone.latest_notes_commit() == (IdentitySample.COMPUTER.value,) * 2
