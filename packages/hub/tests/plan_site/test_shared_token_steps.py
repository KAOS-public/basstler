"""
The plan site's token steps when its token also marks files viewed.
"""

from __future__ import annotations

from basstler.github.permission_level import PermissionLevel
from basstler.github.basstler_project import BasstlerProject
from basstler.github.token_form import (
    RepositoryPermission,
    SharedToken,
    TokenUse,
)
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.user_steps import UserStep, UserSteps
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.review_triage.viewed_request import ReviewTriageSecret
from basstler.github.repository import Repository

# %% the repositories

NOTES = Repository(owner="an-owner", name="notes")
"""
The repository whose notes the site publishes and whose pull requests are marked.
"""

SITE = SiteRepository(hosting_repository=Repository(owner="an-owner", name="plans"))
"""
The site repository, of the same owner.
"""


def viewer_use(owner: str) -> TokenUse:
    """
    :param owner: The owner of the repository whose pull requests are marked.
    :return: The job marking files viewed there.
    """
    return TokenUse(
        purpose="marks files viewed",
        repositories=(Repository(owner=owner, name="notes"),),
        permissions={RepositoryPermission.PULL_REQUESTS: PermissionLevel.WRITE},
        secret=ReviewTriageSecret.VIEWER_TOKEN,
        stored_on=(NOTES,),
    )


def steps(owner: str) -> UserSteps:
    """
    :param owner: The owner of the repository whose pull requests are marked.
    :return: The steps of a site publishing :data:`NOTES`, sharing its token.
    """
    return UserSteps(
        notes_repository=NOTES,
        site=SITE,
        registered=[NOTES.full_name],
        shared_uses=(viewer_use(owner),),
    )


# %% the steps


def test_a_job_on_the_site_owner_s_repositories_is_stored_with_the_build_s_token():
    """
    One command stores the one token as the build's secret and as the other job's.
    """
    shared = steps(SITE.hosting_repository.owner)
    expected = SharedToken.from_requested_use(
        name=BasstlerProject.name,
        requested_use=SITE.token_use(stored_on=[NOTES]),
        candidate_uses=(viewer_use(SITE.hosting_repository.owner),),
    )
    assert (
        shared.pending(step=UserStep.STORE_TOKEN).line,
        [stored.secret for stored in expected.secrets],
    ) == (
        expected.store_command,
        [PlanSiteSecret.TOKEN, ReviewTriageSecret.VIEWER_TOKEN],
    )


def test_the_shared_token_s_form_asks_for_both_jobs_permissions():
    """
    The shared token s form asks for both jobs permissions.
    """
    form_step = steps(SITE.hosting_repository.owner).pending(step=UserStep.CREATE_TOKEN)
    assert [
        f"{permission}={PermissionLevel.WRITE}" in form_step.browser_steps[0]
        for permission in (
            RepositoryPermission.ACTIONS,
            RepositoryPermission.PULL_REQUESTS,
        )
    ] == [True, True]


def test_a_job_on_another_owner_s_repositories_leaves_the_build_s_token_alone():
    """
    A fine-grained token reaches one owner, so the build keeps a token, and steps, of
    its own.
    """
    shared = steps("someone-else")
    alone = UserSteps(notes_repository=NOTES, site=SITE, registered=[NOTES.full_name])
    assert (shared.shared_token, shared.pending(step=UserStep.CREATE_TOKEN)) == (
        None,
        alone.pending(step=UserStep.CREATE_TOKEN),
    )
