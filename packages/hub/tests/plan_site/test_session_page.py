"""
Tests for :mod:`basstler.plan_site.session_page`: a session start naming the plan site
and this session's page on it.
"""

from __future__ import annotations

import os

import pytest

from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.github.remote import GitHubRemote
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import PersonalNotesBranch, PersonalNotesLocation
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan_site.contribution import HubContribution
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.session_page import (
    SessionPageLine,
    SessionPageReport,
    SessionNotes,
)
from basstler.playbook.session_start import StepReport
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout

SITE = SiteAddress(site_url=SiteSampleText.SITE_URL.value)
"""
The plan site the notes name.
"""

PLAN_MANIFEST = TextFile(path=DatasetLocation.DIRECTORY / "plan.yaml").read()
"""
The plan the notes hold.
"""

PLAN = PlanManifest.from_yaml(text=PLAN_MANIFEST)
"""
:data:`PLAN_MANIFEST`, read.
"""

(ITEM,) = PLAN.items
"""
The one item of :data:`PLAN`.
"""

ITEMLESS_BRANCH = "a-branch-without-an-item"
"""
A branch the index gives to :data:`PLAN`, which has no item on it.
"""

# %% the notes a session start fetched


def fetch_notes(
    checkout: ForkCheckout,
    site_url: str | None,
    remote_name: RemoteName = RemoteName.ORIGIN,
) -> Repository:
    """
    Publish notes holding :data:`PLAN` and fetch them as a session start does.

    :param checkout: The checkout the session works in.
    :param site_url: The site address the hub file names, ``None`` before one is chosen.
    :param remote_name: The remote the notes are published to.
    :return: The repository holding the notes.
    """
    remote = GitHubRemote(
        git=GitCommandRunner(working_directory=checkout.project_root),
        location=remote_name,
    )
    tip = RemoteBranch(
        repository=remote, name=PersonalNotesSetting.BRANCH.default
    ).write(
        files={
            SiteProjectLocation.PLAN_HUB.as_posix(): PlanHub(
                registry="owner/registry", site_url=site_url
            ).to_text(),
            ProjectLocation.PLAN_BRANCH_INDEX.as_posix(): "".join(
                f"{branch_name}\t{PLAN.identifier}\n"
                for branch_name in (ITEM.branch, ITEMLESS_BRANCH)
            ),
            PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=PLAN.identifier
            ): PLAN_MANIFEST,
        },
        message="Write the notes",
    )
    remote.git.run("update-ref", FetchedBranchReference.PERSONAL_NOTES.value, tip)
    return remote.github_repository


def session_notes(checkout: ForkCheckout) -> SessionNotes:
    """
    :param checkout: The checkout the session works in.
    :return: The notes fetched there.
    """
    project_root = checkout.project_root
    return SessionNotes(
        notes_branch=PersonalNotesBranch(
            location=PersonalNotesLocation.resolve(
                project_root=project_root, environment=os.environ
            ),
            git=GitCommandRunner(working_directory=project_root),
        )
    )


# %% this session's page


@pytest.mark.parametrize(
    ("branch_name", "plan_identifier", "item_identifier"),
    [
        (ITEM.branch, PLAN.identifier, ITEM.identifier),
        (ITEMLESS_BRANCH, PLAN.identifier, None),
        ("an-untracked-branch", None, None),
    ],
)
def test_links_a_tracked_branch_to_its_plan_on_the_site(
    fork_checkout: ForkCheckout,
    branch_name: str,
    plan_identifier: str | None,
    item_identifier: str | None,
):
    """
    To its item's card where it has one; an untracked branch to its repository's plans.
    """
    notes = fetch_notes(fork_checkout, SITE.site_url)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        "checkout", "-b", branch_name
    )

    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.page_url(
            repository=notes,
            plan_identifier=plan_identifier,
            item_identifier=item_identifier,
        )
    )


def test_links_the_plan_under_the_notes_repository_the_site_lists(
    fork_checkout: ForkCheckout,
):
    """
    The site files plans under the notes repository, which need not be the checkout's.
    """
    notes = fetch_notes(fork_checkout, SITE.site_url, RemoteName.UPSTREAM)
    git = GitCommandRunner(working_directory=fork_checkout.project_root)
    notes_url = Remote(git=git, location=RemoteName.UPSTREAM).url
    git.run("config", PersonalNotesSetting.REMOTE.git_config_key, notes_url)
    git.run("checkout", "-b", ITEMLESS_BRANCH)

    assert notes != GitHubRemote(git=git, location=RemoteName.ORIGIN).github_repository
    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.plan_url(repository=notes, plan_identifier=PLAN.identifier)
    )


def test_names_the_site_alone_where_the_notes_remote_names_no_repository(
    fork_checkout: ForkCheckout,
):
    """
    No page can be told without the repository the site files the plans under.
    """
    fetch_notes(fork_checkout, SITE.site_url)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        "remote", "set-url", RemoteName.ORIGIN, str(fork_checkout.fork_path)
    )

    assert session_notes(fork_checkout).page_url(site=SITE) == (SITE.site_url)


def test_links_the_repository_the_clone_configures_not_git_s_rewrite_of_it(
    fork_checkout: ForkCheckout,
):
    """
    The site files the plans under the owner the notes remote was given with.
    """
    notes = fetch_notes(fork_checkout, SITE.site_url)
    git = GitCommandRunner(working_directory=fork_checkout.project_root)
    configured = git.configured_remote_url(remote=RemoteName.ORIGIN)
    rewritten = configured.replace(notes.owner, "another-owner")
    git.run("config", f"url.{rewritten}.insteadOf", configured)

    assert Remote(git=git, location=RemoteName.ORIGIN).url == rewritten
    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.repository_url(repository=notes)
    )


# %% the row


def test_reports_no_hub_when_the_notes_branch_has_no_hub_file(
    fork_checkout: ForkCheckout,
):
    """
    The row names the notes branch and the skill that registers the repository.
    """
    assert SessionPageReport().run(
        project_root=fork_checkout.project_root
    ) == StepReport(
        line=SessionPageLine.NOT_REGISTERED.format(
            branch_name=PersonalNotesSetting.BRANCH.default
        )
    )


def test_the_row_names_the_site_and_this_session_s_page(fork_checkout: ForkCheckout):
    """
    Both addresses stand on the one line.
    """
    fetch_notes(fork_checkout, SITE.site_url)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        "checkout", "-b", ITEM.branch
    )

    report = SessionPageReport().run(project_root=fork_checkout.project_root)

    assert report == StepReport(
        line=SessionPageLine.REGISTERED.format(
            site=SITE.site_url,
            position=session_notes(fork_checkout).page_url(site=SITE),
        )
    )


def test_a_site_without_an_address_yet_has_no_page(fork_checkout: ForkCheckout):
    """
    The address is chosen when the site is first published.
    """
    fetch_notes(fork_checkout, None)

    assert SessionPageReport().run(
        project_root=fork_checkout.project_root
    ) == StepReport(
        line=SessionPageLine.REGISTERED.format(
            site=SessionPageLine.NOT_PUBLISHED, position=""
        )
    )


def test_the_page_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own names the plan site.
    """
    assert SessionPageReport() in HubContribution.playbook_components
