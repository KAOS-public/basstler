"""
Tests for :mod:`basstler.plan_site.session_page`: a session start naming the plan site
and this session's page on it.
"""

from __future__ import annotations

import os
from pathlib import PurePath, PurePosixPath

import pytest
import yaml

from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import NamedConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteAction
from basstler.github.remote import GitHubRemote
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan_site.contribution import HubContribution
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.session_page import (
    UNPUBLISHED_SITE_ADDRESS,
    SessionNotes,
    SessionPageLine,
    SessionPageReport,
)
from basstler.playbook.session_start import SessionStartPhase, StepReport
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.lost_git_object import lose_file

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

MANIFEST_PATH = PurePosixPath(
    PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier=PLAN.identifier)
)
"""
Where the notes hold :data:`PLAN_MANIFEST`.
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
    manifest_text: str = PLAN_MANIFEST,
    absent: PurePath | None = None,
    listed: tuple[str, ...] = (),
) -> Repository:
    """
    Publish notes holding :data:`PLAN` and fetch them as a session start does.

    :param checkout: The checkout the session works in.
    :param site_url: The site address the hub file names, ``None`` before one is chosen.
    :param remote_name: The remote the notes are published to.
    :param manifest_text: What the notes hold as the plan's manifest.
    :param absent: The one of these files the notes lack, ``None`` for none.
    :param listed: The repositories the hub file lists.
    :return: The repository holding the notes.
    """
    remote = GitHubRemote(
        git=GitCommandRunner(working_directory=checkout.project_root),
        location=remote_name,
    )
    files = {
        SiteProjectLocation.PLAN_HUB: PlanHub(
            registry="owner/registry", repositories=list(listed), site_url=site_url
        ).to_text(),
        ProjectLocation.PLAN_BRANCH_INDEX: "".join(
            f"{branch_name}\t{PLAN.identifier}\n"
            for branch_name in (ITEM.branch, ITEMLESS_BRANCH)
        ),
        MANIFEST_PATH: manifest_text,
    }
    tip = RemoteBranch(
        repository=remote, name=PersonalNotesSetting.BRANCH.default
    ).write(
        files={path.as_posix(): text for path, text in files.items() if path != absent},
        message="Write the notes",
    )
    remote.git.run(
        GitSubcommand.UPDATE_REFERENCE,
        FetchedBranchReference.PERSONAL_NOTES.value,
        str(tip),
    )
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
        GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, branch_name
    )

    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.page_url(
            repository=notes,
            plan_identifier=plan_identifier,
            item_identifier=item_identifier,
        )
    )


@pytest.mark.parametrize(
    ("absent", "plan_identifier"),
    [(MANIFEST_PATH, PLAN.identifier), (ProjectLocation.PLAN_BRANCH_INDEX, None)],
    ids=["manifest", "index"],
)
def test_notes_without_a_file_give_the_page_the_others_name(
    fork_checkout: ForkCheckout, absent: PurePath, plan_identifier: str | None
):
    """
    The plan's page without its manifest, and the repository's plans without an index.
    """
    notes = fetch_notes(fork_checkout, SITE.site_url, absent=absent)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, ITEM.branch
    )

    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.page_url(repository=notes, plan_identifier=plan_identifier)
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
    git.run(
        GitSubcommand.CONFIGURATION,
        PersonalNotesSetting.REMOTE.git_config_key,
        notes_url,
    )
    git.run(GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, ITEMLESS_BRANCH)

    assert notes != GitHubRemote(git=git, location=RemoteName.ORIGIN).github_repository
    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.plan_url(repository=notes, plan_identifier=PLAN.identifier)
    )


def test_links_the_repository_the_notes_were_fetched_from_instead_of_the_configured_one(
    fork_checkout: ForkCheckout,
):
    """
    The configured remote has no notes, so they come from the branch's upstream remote.
    """
    notes = fetch_notes(fork_checkout, SITE.site_url, RemoteName.UPSTREAM)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        GitSubcommand.CHECKOUT,
        GitOption.NEW_BRANCH,
        ITEMLESS_BRANCH,
        GitOption.TRACK,
        f"{RemoteName.UPSTREAM}/main",
    )
    session = session_notes(fork_checkout)

    assert session.notes_branch.location.remote == RemoteName.ORIGIN
    assert session.notes_branch.fetch() == RemoteName.UPSTREAM
    assert session.page_url(site=SITE) == (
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
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        str(fork_checkout.fork_path),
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
    git.run(
        GitSubcommand.CONFIGURATION,
        NamedConfigurationKey.REPLACED_ADDRESS.key(name=rewritten),
        configured,
    )

    assert Remote(git=git, location=RemoteName.ORIGIN).url == rewritten
    assert session_notes(fork_checkout).page_url(site=SITE) == (
        SITE.repository_url(repository=notes)
    )


@pytest.mark.parametrize(
    "lost",
    [ProjectLocation.PLAN_BRANCH_INDEX, MANIFEST_PATH],
    ids=["index", "manifest"],
)
def test_notes_that_cannot_be_read_give_no_wider_page(
    fork_checkout: ForkCheckout, lost: PurePath
):
    """
    Naming the repository's or the plan's page instead would hide the failure.
    """
    fetch_notes(fork_checkout, SITE.site_url)
    git = GitCommandRunner(working_directory=fork_checkout.project_root)
    git.run(GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, ITEM.branch)
    lose_file(
        git=git,
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES),
        path=lost,
    )

    with pytest.raises(GitCommandFailed):
        session_notes(fork_checkout).page_url(site=SITE)


# %% the row


def test_reports_no_hub_when_the_notes_branch_has_no_hub_file(
    fork_checkout: ForkCheckout,
):
    """
    The row names the notes branch and the skill that registers the repository.
    """
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        GitSubcommand.UPDATE_REFERENCE,
        FetchedBranchReference.PERSONAL_NOTES,
        SymbolicReference.HEAD,
    )

    assert SessionPageReport().run(
        project_root=fork_checkout.project_root
    ) == StepReport(
        line=SessionPageLine.NOT_REGISTERED.format(
            branch_name=PersonalNotesSetting.BRANCH.default
        )
    )


def test_the_row_follows_the_notes_settings_of_the_environment(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    The hooks fetch the notes branch those settings name.
    """
    branch_name = "other-notes"
    monkeypatch.setenv(PersonalNotesSetting.BRANCH.environment_variable, branch_name)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        GitSubcommand.UPDATE_REFERENCE,
        FetchedBranchReference.PERSONAL_NOTES,
        SymbolicReference.HEAD,
    )

    assert SessionPageReport().run(
        project_root=fork_checkout.project_root
    ) == StepReport(line=SessionPageLine.NOT_REGISTERED.format(branch_name=branch_name))


def test_the_row_names_the_site_and_this_session_s_page(fork_checkout: ForkCheckout):
    """
    Both addresses stand on the one line.
    """
    fetch_notes(fork_checkout, SITE.site_url)
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, ITEM.branch
    )

    report = SessionPageReport().run(project_root=fork_checkout.project_root)

    assert report == StepReport(
        line=SessionPageLine.REGISTERED.format(
            site=SITE.site_url,
            position=session_notes(fork_checkout).page_url(site=SITE),
        )
    )


def test_the_row_spells_the_repository_as_the_hub_file_lists_it(
    fork_checkout: ForkCheckout,
):
    """
    The site publishes the pages under the spelling the hub file lists, whichever the
    clone's remote uses.
    """
    git = GitCommandRunner(working_directory=fork_checkout.project_root)
    cloned = GitHubRemote(git=git, location=RemoteName.ORIGIN).github_repository
    listed = Repository.parse(text=cloned.full_name.upper())
    fetch_notes(fork_checkout, SITE.site_url, listed=(listed.full_name,))

    report = SessionPageReport().run(project_root=fork_checkout.project_root)

    assert report == StepReport(
        line=SessionPageLine.REGISTERED.format(
            site=SITE.site_url, position=SITE.repository_url(repository=listed)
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
            site=UNPUBLISHED_SITE_ADDRESS, position=""
        )
    )


def test_the_page_is_in_the_default_playbook():
    """
    Every session start without a playbook of its own names the plan site.
    """
    assert SessionPageReport() in HubContribution.playbook_components


def test_a_hub_file_that_cannot_be_read_is_not_reported_as_missing(
    fork_checkout: ForkCheckout,
):
    """
    Registering the repository again would not help.
    """
    fetch_notes(fork_checkout, SITE.site_url)
    lose_file(
        git=GitCommandRunner(working_directory=fork_checkout.project_root),
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES),
        path=SiteProjectLocation.PLAN_HUB,
    )

    with pytest.raises(GitCommandFailed):
        SessionPageReport().run(project_root=fork_checkout.project_root)


def test_a_manifest_that_is_no_yaml_is_named_by_its_path(fork_checkout: ForkCheckout):
    """
    The reader is told which of the notes' files to correct.
    """
    fetch_notes(fork_checkout, SITE.site_url, manifest_text="items: [")
    GitCommandRunner(working_directory=fork_checkout.project_root).run(
        GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, ITEM.branch
    )

    with pytest.raises(yaml.MarkedYAMLError) as raised:
        session_notes(fork_checkout).page_url(site=SITE)

    assert raised.value.problem_mark.name == MANIFEST_PATH.as_posix()


def test_the_page_is_looked_up_beside_the_other_checks():
    """
    The look-up changes nothing, so it need not wait for the steps that do.
    """
    assert SessionPageReport().phase is SessionStartPhase.CHECK
