"""
Filling GitHub's new fine-grained token form in from its address, and one token doing
several jobs.
"""

from __future__ import annotations

from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

from basstler.github.permission_level import PermissionLevel
from basstler.github.actions_secret import ActionsSecret
from basstler.github.token_form import (
    FineGrainedTokenForm,
    RepositoryPermission,
    SharedToken,
    StoredSecret,
    TokenFormParameter,
    TokenUse,
)
from basstler.github.repository import Repository

# %% the filled-in form

FORM = FineGrainedTokenForm(
    name="a token",
    description="what it is for",
    resource_owner="an-owner",
    permissions={RepositoryPermission.PULL_REQUESTS: PermissionLevel.WRITE},
)
"""
A form with every field and one permission filled in.
"""


def test_every_field_and_permission_is_filled_in():
    """Every field and permission is filled in."""
    fields = parse_qs(urlsplit(FORM.url).query)
    assert fields == {
        TokenFormParameter.NAME: [FORM.name],
        TokenFormParameter.DESCRIPTION: [FORM.description],
        TokenFormParameter.RESOURCE_OWNER: [FORM.resource_owner],
        RepositoryPermission.PULL_REQUESTS: [PermissionLevel.WRITE],
    }


# %% one token for several jobs


class SecretOfAJob(ActionsSecret):
    """
    The secrets the jobs these tests join store the token as.
    """

    BUILD = "BUILD_TOKEN"
    """
    Read by the job starting the build.
    """

    REVIEW = "REVIEW_TOKEN"
    """
    Read by the job reading pull requests.
    """


SITE = Repository(owner="an-owner", name="site")
"""
A repository whose Actions one job starts.
"""

NOTES = Repository(owner="an-owner", name="notes")
"""
The repository storing the token, whose pull requests another job reads.
"""

BUILD = TokenUse(
    purpose="starts the build",
    repositories=(SITE,),
    permissions={RepositoryPermission.ACTIONS: PermissionLevel.WRITE},
    secret=SecretOfAJob.BUILD,
    stored_on=(NOTES,),
)
"""
A job starting a workflow on one repository.
"""

REVIEW = TokenUse(
    purpose="reads pull requests",
    repositories=(NOTES,),
    permissions={
        RepositoryPermission.PULL_REQUESTS: PermissionLevel.WRITE,
        RepositoryPermission.CONTENTS: PermissionLevel.READ,
    },
    secret=SecretOfAJob.REVIEW,
    stored_on=(NOTES,),
)
"""
A job on the same owner's repositories as :data:`BUILD`.
"""


def test_a_job_on_another_owner_s_repositories_is_not_joined():
    """A job on another owner s repositories is not joined."""
    elsewhere = replace(
        REVIEW, repositories=(Repository(owner="someone-else", name="notes"),)
    )
    assert SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=(elsewhere,)
    ).uses == (BUILD,)


def test_a_job_whose_owner_is_spelled_in_another_letter_case_is_joined():
    """
    GitHub ignores the letter case of an owner, so one token does both jobs.
    """
    respelled = replace(
        REVIEW,
        repositories=tuple(
            replace(repository, owner=repository.owner.upper())
            for repository in REVIEW.repositories
        ),
    )
    assert SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=(respelled,)
    ).uses == (BUILD, respelled)


def test_the_joined_token_grants_every_job_s_permissions():
    """The joined token grants every job s permissions."""
    token = SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=(REVIEW,)
    )
    assert token.form.permissions == BUILD.permissions | REVIEW.permissions


def test_a_permission_two_jobs_need_gets_the_broader_level():
    """A permission two jobs need gets the broader level."""
    writer = replace(
        BUILD, permissions={RepositoryPermission.CONTENTS: PermissionLevel.WRITE}
    )
    token = SharedToken.from_requested_use(
        name="a token", requested_use=REVIEW, candidate_uses=(writer,)
    )
    assert token.form.permissions[RepositoryPermission.CONTENTS] == (
        PermissionLevel.WRITE
    )


def test_the_joined_token_reaches_each_job_s_repository_once():
    """The joined token reaches each job s repository once."""
    token = SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=(REVIEW,)
    )
    assert token.repositories == [SITE, NOTES]


def test_the_joined_token_is_stored_as_every_job_s_secret():
    """The joined token is stored as every job s secret."""
    token = SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=(REVIEW,)
    )
    assert token.secrets == [
        StoredSecret(repository=NOTES, secret=BUILD.secret),
        StoredSecret(repository=NOTES, secret=REVIEW.secret),
    ]


def test_a_token_stored_as_several_secrets_is_asked_for_once():
    """A token stored as several secrets is asked for once."""
    command = SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=(REVIEW,)
    ).store_command
    assert (command.count("read -rsp"), command.count("gh secret set")) == (1, 2)


def test_a_token_stored_as_one_secret_is_stored_by_one_gh_command_prompting_for_it():
    """
    ``gh secret set`` asks for the value itself, so no shell prompt wraps it.
    """
    assert SharedToken.from_requested_use(
        name="a token", requested_use=BUILD, candidate_uses=()
    ).store_command == (f"gh secret set {BUILD.secret} --repo {NOTES.full_name}")
