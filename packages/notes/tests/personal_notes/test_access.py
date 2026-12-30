"""
Tests for :mod:`basstler.personal_notes.access`: whether a cloud session reaches a
personal-notes repository other than its checkout's.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from http import HTTPStatus

from basstler.github.client import (
    GitHubAttemptClient,
    GitHubResponse,
    GitHubWrite,
    HttpMethod,
)
from basstler.github.credential import CredentialProvider
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.repository import Repository
from basstler.personal_notes.access import NotesRepositoryAccess

from basstler_testing.network_timeout import forbid_runners_with_network_timeout
from basstler_testing.scratch_repository import ScratchRepository

CHECKOUT = Repository.parse(text="an-owner/a-project")
"""
The repository the session's checkout is a clone of.
"""

SEPARATE_NOTES = Repository.parse(text="an-owner/a-project-notes")
"""
A notes repository other than :data:`CHECKOUT`.
"""

RETRY = "run-it-again"
"""
The command the session is told to run once the notes repository is attached.
"""

# %% a GitHub answering from memory


@dataclass(kw_only=True)
class RepositoryReadingClient(GitHubAttemptClient):
    """
    Answers every repository read, or refuses it with :attr:`refusal`, recording what
    was read.
    """

    refusal: HTTPStatus | None = None
    """
    The status every read is refused with, ``None`` to answer it.
    """

    reads: list[str] = field(default_factory=list)
    """
    Every path read, oldest first.
    """

    def attempt_get(self, *, path: str) -> GitHubResponse:
        self.reads.append(path)
        if self.refusal is None:
            return GitHubResponse(body={})
        return GitHubResponse(
            body=None,
            failure=GitHubRequestFailed(
                status=self.refusal,
                detail="",
                method=HttpMethod.GET,
                path=path,
                credential_origin=CredentialProvider.CALLER,
            ),
        )

    def attempt_send(self, *, write: GitHubWrite) -> GitHubResponse:
        raise AssertionError(f"the access check sent a write: {write}")


# %% checking the access


def test_notes_in_the_checkout_s_own_repository_need_no_read():
    """
    Notes in the checkout s own repository need no read.
    """
    client = RepositoryReadingClient(refusal=HTTPStatus.FORBIDDEN)

    access = NotesRepositoryAccess(
        notes_repository=CHECKOUT, checkout_repository=CHECKOUT
    )

    assert access.missing_access(client=client, retry_command=RETRY) is None
    assert client.reads == []


def test_a_readable_separate_notes_repository_is_reported_as_reachable():
    """
    A readable separate notes repository is reported as reachable.
    """
    client = RepositoryReadingClient()

    access = NotesRepositoryAccess(
        notes_repository=SEPARATE_NOTES, checkout_repository=CHECKOUT
    )

    assert access.missing_access(client=client, retry_command=RETRY) is None
    assert client.reads == [SEPARATE_NOTES.api_path]


def test_a_refused_separate_notes_repository_is_reported_with_how_to_attach_it():
    """
    A refused separate notes repository is reported with how to attach it.
    """
    client = RepositoryReadingClient(refusal=HTTPStatus.FORBIDDEN)
    access = NotesRepositoryAccess(
        notes_repository=SEPARATE_NOTES, checkout_repository=CHECKOUT
    )

    missing = access.missing_access(client=client, retry_command=RETRY)

    assert missing.endswith(access.attachment(retry_command=RETRY).instruction())


def test_the_refusal_is_named_in_the_report():
    """
    The refusal is named in the report.
    """
    client = RepositoryReadingClient(refusal=HTTPStatus.FORBIDDEN)
    access = NotesRepositoryAccess(
        notes_repository=SEPARATE_NOTES, checkout_repository=CHECKOUT
    )

    missing = access.missing_access(client=client, retry_command=RETRY)

    refusal = client.attempt_get(path=SEPARATE_NOTES.api_path).failure
    assert refusal.error_message() in missing


def test_the_attachment_names_the_notes_repository_and_the_retry():
    """
    The attachment names the notes repository and the retry.
    """
    attachment = NotesRepositoryAccess(
        notes_repository=SEPARATE_NOTES, checkout_repository=CHECKOUT
    ).attachment(retry_command=RETRY)

    assert attachment.repository == SEPARATE_NOTES
    assert attachment.retry_command == RETRY


# %% reading both repositories from the clone


def test_the_repositories_are_read_from_the_configured_urls(
    scratch_repository: ScratchRepository,
):
    """
    Both are read from the URLs the clone configures, not from git's rewrite of them to
    where it actually fetches.
    """
    scratch_repository.serve_origin_as(clone_url=CHECKOUT.clone_url)
    scratch_repository.serve_notes_remote_as(clone_url=SEPARATE_NOTES.clone_url)

    access = NotesRepositoryAccess.from_clone(
        project_root=scratch_repository.project_root, environment={}
    )

    assert access == NotesRepositoryAccess(
        notes_repository=SEPARATE_NOTES, checkout_repository=CHECKOUT
    )


def test_a_notes_remote_naming_no_repository_has_no_access_to_check(
    scratch_repository: ScratchRepository,
):
    """
    A notes remote given as a local path, as in a clone set up by hand, names no GitHub
    repository a session could attach.
    """
    scratch_repository.serve_origin_as(clone_url=CHECKOUT.clone_url)
    scratch_repository.resolve_notes_remote_to()

    assert (
        NotesRepositoryAccess.from_clone(
            project_root=scratch_repository.project_root, environment={}
        )
        is None
    )


def test_reading_the_repositories_builds_no_runner_with_the_network_timeout(
    scratch_repository: ScratchRepository, monkeypatch
):
    """
    Skills read them too, so the read is not limited to what a hook may wait.
    """
    scratch_repository.serve_origin_as(clone_url=CHECKOUT.clone_url)
    scratch_repository.serve_notes_remote_as(clone_url=SEPARATE_NOTES.clone_url)
    forbid_runners_with_network_timeout(monkeypatch)

    NotesRepositoryAccess.from_clone(
        project_root=scratch_repository.project_root, environment={}
    )
