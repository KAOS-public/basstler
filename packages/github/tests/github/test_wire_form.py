"""
Tests for the forms GitHub's payloads write a branch, a pull request or a repository in.
"""

from __future__ import annotations

from typing import Annotated, Any

import pytest
from pydantic import TypeAdapter, ValidationError

from basstler.git.branch import Branch
from basstler.github.exceptions import RepositoryUnknown
from basstler.github.repository import (
    HasRepository,
    MalformedRepositoryError,
    Repository,
)
from basstler.github.repository_details import RepositoryDetails, RepositoryDetailsRead
from basstler.git.commit import GitCommit
from basstler.github.rest_models import PullRequestEnd, PullRequestEndForm, RestReview
from basstler.github.wire_form import CommitObjectHash, RepositoryFullName, WireForm
from basstler.json_model import ValidatedJSONModel


REPOSITORY = Repository(owner="an-owner", name="a-project")
"""
The repository every payload in these tests is read from.
"""

FORK = Repository(owner="a-forker", name="a-project")
"""
A fork of :data:`REPOSITORY`.
"""

DETAILS = {"default_branch": "trunk", "fork": False, "private": False}
"""
A repository resource of a repository that is no fork.
"""

# %% a branch named by text


def test_a_branch_named_by_text_belongs_to_the_repository_read():
    """
    A branch named by text belongs to the repository read.
    """
    details = RepositoryDetailsRead(repository=REPOSITORY).parse(body=DETAILS)

    assert details.default_branch == Branch(
        repository=REPOSITORY, name=DETAILS["default_branch"]
    )


def test_a_branch_named_by_text_outside_a_read_has_no_repository():
    """
    A branch named by text outside a read has no repository.
    """
    with pytest.raises(ValidationError) as raised:
        RepositoryDetails.from_json(data=DETAILS)

    assert isinstance(raised.value.errors()[0]["ctx"]["error"], RepositoryUnknown)


def test_a_branch_named_by_text_is_written_as_its_name():
    """
    A branch named by text is written as its name.
    """
    details = RepositoryDetailsRead(repository=REPOSITORY).parse(body=DETAILS)

    assert details.to_json()["default_branch"] == details.default_branch.name


# %% a branch of a repository the payload names


def test_a_fork_s_parent_default_branch_belongs_to_the_parent():
    """
    A fork s parent default branch belongs to the parent.
    """
    details = RepositoryDetailsRead(repository=FORK).parse(
        body={
            **DETAILS,
            "fork": True,
            "parent": {"full_name": REPOSITORY.full_name, "default_branch": "main"},
        }
    )

    assert details.parent.default_branch == Branch(repository=REPOSITORY, name="main")


def test_a_pull_request_end_belongs_to_the_repository_its_payload_names():
    """
    A pull request end belongs to the repository its payload names.
    """
    end = PullRequestEndForm().read(
        value={
            "ref": "topic",
            "sha": "a-commit",
            "repo": {"full_name": FORK.full_name},
        },
        read=HasRepository(repository=REPOSITORY),
    )

    assert end == PullRequestEnd(
        repository=FORK, name="topic", commit=GitCommit(object_hash="a-commit")
    )


def test_a_pull_request_end_whose_repository_was_deleted_cannot_be_read():
    """
    A pull request end whose repository was deleted cannot be read.
    """
    with pytest.raises(RepositoryUnknown):
        PullRequestEndForm().read(
            value={"ref": "topic", "sha": "a-commit", "repo": None}, read=None
        )


def test_a_pull_request_end_is_written_back_as_it_was_read():
    """
    A pull request end is written back as it was read.
    """
    end = PullRequestEnd(
        repository=FORK, name="topic", commit=GitCommit(object_hash="a-commit")
    )
    form = PullRequestEndForm()

    assert form.read(value=form.write(owned=end), read=None) == end


# %% a repository named by its full name


class RepositoryNamingPayload(ValidatedJSONModel):
    """
    A payload naming one repository by its full name.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository the payload names.
    """


def test_a_repository_named_by_its_full_name_is_read_as_that_repository():
    """
    ``owner/name`` reads as the repository of that owner and name.
    """
    payload = RepositoryNamingPayload.from_json(data={"repository": FORK.full_name})

    assert payload.repository == FORK


def test_a_repository_named_by_its_full_name_is_written_as_its_full_name():
    """
    Writing gives back the ``owner/name`` the payload was read from.
    """
    payload = RepositoryNamingPayload(repository=FORK)

    assert payload.to_json() == {"repository": FORK.full_name}


def test_a_repository_named_without_its_owner_cannot_be_read():
    """
    A bare name is refused for the reason :meth:`Repository.parse` refuses it.
    """
    with pytest.raises(ValidationError) as raised:
        RepositoryNamingPayload.from_json(data={"repository": FORK.name})

    assert isinstance(
        raised.value.errors()[0]["ctx"]["error"], MalformedRepositoryError
    )


# %% a commit named by its object hash

REVIEW = {
    "user": {"login": "a-reviewer"},
    "state": "APPROVED",
    "body": "",
    "submitted_at": "2026-08-06T09:15:00Z",
    "commit_id": "0123456789abcdef0123456789abcdef01234567",
}
"""
A review resource, naming the commit it was submitted against.
"""


def test_a_commit_named_by_its_object_hash_is_read_as_that_commit():
    """
    A commit named by its object hash is read as that commit.
    """
    review = RestReview.from_json(data=REVIEW)

    assert review.commit == GitCommit(object_hash=REVIEW["commit_id"])


def test_a_commit_named_by_its_object_hash_is_written_as_its_object_hash():
    """
    A commit named by its object hash is written as its object hash.
    """
    review = RestReview.from_json(data=REVIEW)

    assert review.to_json()["commit_id"] == review.commit.object_hash


def test_a_review_whose_commit_github_no_longer_knows_has_no_commit():
    """
    A review whose commit github no longer knows has no commit.
    """
    review = RestReview.from_json(data={**REVIEW, "commit_id": None})

    assert review.commit is None


def test_a_review_without_the_commit_key_cannot_be_read():
    """
    A review without the commit key cannot be read.
    """
    payload = {key: value for key, value in REVIEW.items() if key != "commit_id"}

    with pytest.raises(ValidationError):
        RestReview.from_json(data=payload)


# %% what a JSON schema says of a form


@pytest.mark.parametrize(
    ("form", "value_type", "described"),
    [
        (RepositoryFullName(), Repository, {"type": "string"}),
        (CommitObjectHash(), GitCommit, {}),
    ],
    ids=["says what it writes", "does not say"],
)
def test_a_schema_describes_what_a_form_writes(
    form: WireForm[Any], value_type: type, described: dict[str, Any]
):
    """
    A form that does not say may write anything.
    """
    field = TypeAdapter(Annotated[value_type, form])

    assert field.json_schema(mode="serialization") == described
