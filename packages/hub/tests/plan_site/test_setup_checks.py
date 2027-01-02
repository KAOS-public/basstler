"""
Tests for :mod:`basstler.plan_site.setup_checks`: whether a push, and this session, can
start the plan site's build.
"""

from __future__ import annotations

import json
import sys
from http import HTTPStatus
from pathlib import Path

import pytest

from basstler.git.branch import Branch
from basstler.git.commands import GitCommandFailed, TransientGitSetting
from basstler.git.revision import UnresolvedRevision
from basstler.git_subcommand import GitSubcommand, RemoteAction
from basstler.github.client import GitHubRestClient
from basstler.github.exceptions import GitHubCredentialUnavailableError
from basstler.github.repository import Repository
from basstler.github.run_listing import RunListing
from basstler.locations import ClaudeCodeVariable
from basstler.plan_site import publication
from basstler.plan_site.build_start import NO_SITE_REPOSITORY, SiteAccess
from basstler.plan_site.contribution import HubContribution
from basstler.plan_site.dispatch_check import DispatchCheck
from basstler.plan_site.exceptions import (
    NotesRepositoryUnresolvedError,
    RegistryUnreadableError,
)
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.session_start_steps import SiteAccessCheck
from basstler.plan_site.setup_checks import (
    PlanSiteAccessCheck,
    PlanSiteBuildsCheck,
    PlanSiteCheck,
)
from basstler.plan_site.site_builds import SiteBuilds
from basstler.plan_site.site_record import FetchedSiteRecord
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.user_steps import LocalSiteRecommendation
from basstler.plan_site.workflows import DispatchWorkflow, SiteWorkflow
from basstler.plugin_root import PluginRoot
from basstler.setup.report import CheckResult, CheckStatus, InspectedClone
from basstler.shell_configuration import FetchedBranchReference

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.github.path_answering_client import PathAnsweringClient
from basstler_testing.inspected_clone import clone_of
from basstler_testing.lost_git_object import lose_file
from basstler_testing.plan_site.notes_remote import publish_notes
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)

from .site_answering_client import SiteAnsweringClient
from basstler.text_file import TextFile

NOTES_REPOSITORY = Repository.parse(text="an-owner/a-repository")
"""
The repository the notes are kept in.
"""

OTHER_REPOSITORY = Repository.parse(text="an-owner/another-repository")
"""
Another repository the plan site publishes.
"""

SITE = SiteRepository(repository=Repository.parse(text="an-owner/plans"))
"""
The repository the plan site is built in.
"""

DISPATCH_WORKFLOW = DispatchWorkflow(
    notes_repository=NOTES_REPOSITORY,
    notes_branch=ScratchBranch.PERSONAL_NOTES,
    site=SITE,
)
"""
The workflow starting :data:`SITE`'s build on a push.
"""

RUNS_SUCCEEDED = json.loads(
    TextFile(path=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_SUCCEEDED).read()
)
"""
A listing whose latest dispatch run succeeded.
"""


def list_site(
    repository: ScratchRepository,
    *,
    site_url: str | None = SITE.site_url,
    registry: Repository = NOTES_REPOSITORY,
    repositories: tuple[Repository, ...] = (NOTES_REPOSITORY,),
) -> None:
    """
    Record a plan site in the notes.

    :param repository: The clone whose notes record it.
    :param site_url: The site's address.
    :param registry: The repository whose copy lists every repository.
    :param repositories: The repositories this copy lists.
    """
    hub = PlanHub(
        site_url=site_url,
        registry=registry.full_name,
        repositories=[listed.full_name for listed in repositories],
    )
    repository.update_notes_branch_file(
        relative_path=SiteProjectLocation.PLAN_HUB, content=hub.to_text()
    )


def start_build_on_push(repository: ScratchRepository) -> None:
    """
    Give the notes, kept on GitHub, the workflow starting the build.

    :param repository: The clone whose notes hold it.
    """
    repository.update_notes_branch_file(
        relative_path=DispatchWorkflow.location, content=DISPATCH_WORKFLOW.text
    )
    repository.serve_notes_remote_as(clone_url=NOTES_REPOSITORY.clone_url)


def runs_of(*repositories: Repository) -> PathAnsweringClient:
    """
    :param repositories: The repositories whose latest dispatch run succeeded.
    :return: A client answering their runs, and nothing else.
    """
    return PathAnsweringClient(
        answers={
            RunListing.path(
                branch=Branch(repository=repository, name=ScratchBranch.PERSONAL_NOTES)
            ): RUNS_SUCCEEDED
            for repository in repositories
        }
    )


def follow_the_notes_of_another_remote(repository: ScratchRepository) -> None:
    """
    Leave the configured remote without notes, so those of the remote the checked out
    branch follows are fetched.

    :param repository: The clone.
    """
    repository.track_notes_on_fork()
    repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(
            repository.project_root.parent / "without-notes.git"
        )
    )


# %% notes without the workflow


def test_notes_without_a_site_say_how_to_publish(notes_repository: ScratchRepository):
    """
    Nobody has to have a plan site.
    """
    result = PlanSiteCheck().result(clone=clone_of(notes_repository))

    assert result == CheckResult(
        status=CheckStatus.INFORMATIONAL,
        detail=f"'{ScratchBranch.PERSONAL_NOTES}' does not start a plan site build - to "
        f"publish this repository's plans, run: {Path(sys.executable).as_posix()} -m "
        f"{publication.__name__}",
    )


@pytest.mark.parametrize("is_listed", [False, True], ids=["no site", "listed"])
def test_a_private_repository_without_the_workflow_is_pointed_at_the_local_site(
    is_listed: bool, notes_repository: ScratchRepository
):
    """
    The published site leaves its plans out, so publishing them is not proposed.
    """
    if is_listed:
        list_site(notes_repository)
    notes_repository.serve_notes_remote_as(clone_url=NOTES_REPOSITORY.clone_url)
    client = PathAnsweringClient(
        answers={
            NOTES_REPOSITORY.api_path: json.loads(
                TextFile(path=DatasetLocation.REPOSITORY_PRIVATE).read()
            )
        }
    )

    result = PlanSiteCheck(client=client).result(clone=clone_of(notes_repository))

    assert result == CheckResult(
        status=CheckStatus.INFORMATIONAL,
        detail=LocalSiteRecommendation.advise_on_private(NOTES_REPOSITORY),
    )


@pytest.mark.parametrize("has_credential", [True, False], ids=["refused", "no token"])
def test_a_repository_not_known_to_be_private_is_told_how_to_publish(
    has_credential: bool,
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Without a token GitHub is not asked, and the row stays informational.
    """
    notes_repository.serve_notes_remote_as(clone_url=NOTES_REPOSITORY.clone_url)
    monkeypatch.setattr(GitHubRestClient, "found_credential", None)
    client = PathAnsweringClient() if has_credential else GitHubRestClient()

    result = PlanSiteCheck(client=client).result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.INFORMATIONAL
    assert publication.__name__ in result.detail


def test_a_listed_repository_without_the_workflow_is_told_which_site_it_misses(
    notes_repository: ScratchRepository,
):
    """
    The site exists; only a push does not start its build.
    """
    list_site(notes_repository)

    result = PlanSiteCheck().result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.INFORMATIONAL
    assert result.detail.startswith(f"the plan site {SITE.site_url} exists, but ")


def test_a_clone_without_a_notes_remote_has_no_site_to_reach(
    clone_without_origin: ForkCheckout,
):
    """
    It has no notes, so there is no site repository to give the session access to.
    """
    result = PlanSiteAccessCheck().result(
        clone=InspectedClone(
            project_root=clone_without_origin.project_root,
            plugin_root=PluginRoot(directory=RepositoryLocation.PLUGIN.value),
        )
    )

    assert result.status is CheckStatus.INFORMATIONAL
    assert result.detail.startswith("not checked - the branch that would ")


def test_the_access_check_does_not_say_there_is_no_plan_site_when_the_notes_are_unreachable(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Notes that cannot be read may record a plan site, so git's error is the answer.
    """
    fork_checkout.run_git(
        GitSubcommand.REMOTE,
        RemoteAction.SET_URL,
        RemoteName.ORIGIN,
        (tmp_path / "unreachable").as_uri(),
    )

    with pytest.raises(GitCommandFailed):
        PlanSiteAccessCheck().result(
            clone=InspectedClone(
                project_root=fork_checkout.project_root,
                plugin_root=PluginRoot(directory=RepositoryLocation.PLUGIN.value),
            )
        )


@pytest.mark.parametrize(
    "check", [PlanSiteCheck(), PlanSiteAccessCheck()], ids=["build", "access"]
)
def test_notes_without_a_branch_leave_the_site_unchecked(
    check: PlanSiteCheck | PlanSiteAccessCheck,
    notes_repository: ScratchRepository,
    tmp_path: Path,
):
    """
    The notes branch's own row says what to set up.
    """
    notes_repository.resolve_notes_remote_to(
        remote=initialize_bare_repository(tmp_path / "empty.git")
    )

    result = check.result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.INFORMATIONAL
    assert result.detail.startswith("not checked - the branch that would ")


# %% notes with the workflow


def test_the_workflow_is_reported_as_its_runs_say(notes_repository: ScratchRepository):
    """
    As the dispatch check words it.
    """
    start_build_on_push(notes_repository)
    clone = clone_of(notes_repository)
    client = runs_of(NOTES_REPOSITORY)

    result = PlanSiteCheck(client=client).result(clone=clone)

    assert (
        result
        == DispatchCheck.read_recorded(
            record=FetchedSiteRecord(notes=clone.fetched_notes()), client=client
        ).result()
    )
    assert SITE.repository.full_name in result.detail


def test_every_other_repository_is_reported_beside_the_clone_s_own(
    notes_repository: ScratchRepository, git_calls: list[tuple[str, ...]]
):
    """
    A copy that is the registry's own is not fetched a second time to be read.
    """
    list_site(notes_repository, repositories=(OTHER_REPOSITORY, NOTES_REPOSITORY))
    start_build_on_push(notes_repository)
    git_calls.clear()

    result = PlanSiteCheck(client=runs_of(NOTES_REPOSITORY, OTHER_REPOSITORY)).result(
        clone=clone_of(notes_repository)
    )

    (other,) = result.other_repositories
    assert other.status is CheckStatus.INFORMATIONAL
    assert OTHER_REPOSITORY.full_name in other.detail
    assert [call[0] for call in git_calls].count("fetch") == 1


def test_the_registry_s_own_copy_says_which_repositories_there_are(
    notes_repository: ScratchRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The clone's copy may list fewer.
    """
    registry_copy = PlanHub(
        registry=OTHER_REPOSITORY.full_name,
        repositories=[NOTES_REPOSITORY.full_name, OTHER_REPOSITORY.full_name],
    )
    publish_notes(
        tmp_path / "github",
        OTHER_REPOSITORY,
        {Path(SiteProjectLocation.PLAN_HUB.name): registry_copy.to_text()},
    )
    list_site(notes_repository, registry=OTHER_REPOSITORY)
    start_build_on_push(notes_repository)
    serve_github_from(tmp_path / "github", monkeypatch=monkeypatch)

    result = PlanSiteCheck(client=runs_of(NOTES_REPOSITORY)).result(
        clone=clone_of(notes_repository)
    )

    assert len(result.other_repositories) == 1


def serve_github_from(directory: Path, *, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Make every git command take GitHub's repositories from a directory.

    :param directory: What stands in for GitHub.
    :param monkeypatch: What sets the environment.
    """
    host_url, _, _ = NOTES_REPOSITORY.clone_url.partition(NOTES_REPOSITORY.full_name)
    rewriting = TransientGitSetting(
        key=ScratchRepository.url_rewriting_key(replacement=f"{directory.as_posix()}/"),
        value=host_url,
    )
    for name, value in rewriting.variables(environment={}).items():
        monkeypatch.setenv(name, value)


def test_a_registry_that_cannot_be_read_is_not_said_to_list_nothing(
    notes_repository: ScratchRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    The check's row then says why the site was not checked.
    """
    list_site(notes_repository, registry=OTHER_REPOSITORY)
    start_build_on_push(notes_repository)
    serve_github_from(tmp_path / "nothing-here", monkeypatch=monkeypatch)

    with pytest.raises(RegistryUnreadableError):
        PlanSiteCheck(client=runs_of(NOTES_REPOSITORY)).result(
            clone=clone_of(notes_repository)
        )


def test_a_workflow_on_notes_kept_off_github_is_not_checked(
    notes_repository: ScratchRepository,
):
    """
    There are no runs to read.
    """
    start_build_on_push(notes_repository)
    notes_repository.resolve_notes_remote_to()

    with pytest.raises(NotesRepositoryUnresolvedError):
        PlanSiteCheck().result(clone=clone_of(notes_repository))


# %% the access to the site repository


def test_a_clone_no_plan_site_lists_starts_no_build(
    notes_repository: ScratchRepository,
):
    """
    Nothing is asked of GitHub.
    """
    client = SiteAnsweringClient()

    result = PlanSiteAccessCheck(client=client).result(clone=clone_of(notes_repository))

    assert result.status is CheckStatus.INFORMATIONAL
    assert result.detail.startswith("no plan site lists this repository")
    assert client.reads == []


@pytest.mark.parametrize(
    "site_url", [None, "https://plans.example.org/"], ids=["none", "not-on-pages"]
)
def test_a_site_no_repository_is_known_to_build_is_context(
    site_url: str | None, notes_repository: ScratchRepository
):
    """
    There is no repository whose access could be checked.
    """
    list_site(notes_repository, site_url=site_url)

    result = PlanSiteAccessCheck().result(clone=clone_of(notes_repository))

    assert result == CheckResult(
        status=CheckStatus.INFORMATIONAL, detail=NO_SITE_REPOSITORY
    )


def test_a_site_only_another_remote_s_notes_record_is_not_the_one_saved_to(
    notes_repository: ScratchRepository,
):
    """
    A plan save looks for the site on the configured remote.
    """
    list_site(notes_repository)
    follow_the_notes_of_another_remote(notes_repository)

    result = PlanSiteAccessCheck().result(clone=clone_of(notes_repository))

    assert result.detail == NO_SITE_REPOSITORY


@pytest.mark.parametrize("in_cloud_session", [True, False], ids=["cloud", "local"])
def test_a_session_that_reaches_the_site_repository_passes(
    in_cloud_session: bool,
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A plan save then starts the build itself.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, str(in_cloud_session).lower())
    list_site(notes_repository)

    result = PlanSiteAccessCheck(client=SiteAnsweringClient()).result(
        clone=clone_of(notes_repository)
    )

    assert result.status is CheckStatus.OK


@pytest.mark.parametrize(
    ("in_cloud_session", "status"),
    [(True, CheckStatus.NEEDS_SETUP), (False, CheckStatus.INFORMATIONAL)],
    ids=["cloud", "local"],
)
@pytest.mark.parametrize(
    "refusal", [HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND]
)
def test_a_missing_access_is_said_on_one_line_with_how_to_get_it(
    refusal: HTTPStatus,
    in_cloud_session: bool,
    status: CheckStatus,
    notes_repository: ScratchRepository,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Only a cloud session can get it by itself, by attaching the repository.
    """
    monkeypatch.setenv(ClaudeCodeVariable.REMOTE, str(in_cloud_session).lower())
    list_site(notes_repository)
    client = SiteAnsweringClient(refusal=refusal)

    result = PlanSiteAccessCheck(client=client).result(clone=clone_of(notes_repository))

    missing = SiteAccess(site=SITE).missing_access(
        client=client, in_cloud_session=in_cloud_session
    )
    assert result == CheckResult(status=status, detail=" ".join(missing.split()))


def test_a_session_without_a_credential_is_not_said_to_lack_the_access(
    notes_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    Nothing was asked of GitHub.
    """
    monkeypatch.setattr(GitHubRestClient, "found_credential", None)
    list_site(notes_repository)

    with pytest.raises(GitHubCredentialUnavailableError):
        PlanSiteAccessCheck().result(clone=clone_of(notes_repository))


@pytest.mark.parametrize(
    "check", [PlanSiteCheck(), PlanSiteAccessCheck()], ids=["build", "access"]
)
def test_a_hub_file_the_clone_lost_is_not_said_to_be_missing(
    check: PlanSiteCheck | PlanSiteAccessCheck, notes_repository: ScratchRepository
):
    """
    Notes without one list no site, which is not known here.
    """
    list_site(notes_repository)
    clone = clone_of(notes_repository)
    notes = clone.fetched_notes()
    lose_file(
        git=notes.branch.git,
        revision=UnresolvedRevision(expression=FetchedBranchReference.PERSONAL_NOTES),
        path=SiteProjectLocation.PLAN_HUB,
    )

    with pytest.raises(GitCommandFailed):
        check.result(clone=clone)


# %% what a session start reads once


def test_the_access_is_read_once_for_every_row_about_it(
    notes_repository: ScratchRepository,
):
    """
    The session start's own row included, from notes no remote is asked for again.
    """
    list_site(notes_repository)
    clone_of(notes_repository).fetched_notes()
    client = SiteAnsweringClient()

    SiteAccessCheck(client=client).run(project_root=notes_repository.project_root)
    PlanSiteAccessCheck(client=client).result(
        clone=clone_of(notes_repository, has_fetched_notes=True)
    )

    assert client.reads == [SITE.repository.api_path]


def test_the_checks_are_in_the_default_playbook():
    """
    Every project without a playbook of its own is told about its plan site.
    """
    for check in (PlanSiteCheck(), PlanSiteAccessCheck()):
        assert check in HubContribution.playbook_components


# %% the builds themselves


def test_a_listed_site_that_never_built_needs_setup(
    notes_repository: ScratchRepository,
):
    """
    The site the notes name is read, and one without a build is reported.
    """
    list_site(notes_repository)
    start_build_on_push(notes_repository)
    client = PathAnsweringClient(
        answers={
            RunListing.workflow_path(
                repository=SITE.repository, workflow=SiteWorkflow.location
            ): {"workflow_runs": []}
        }
    )

    result = PlanSiteBuildsCheck(client=client).result(clone=clone_of(notes_repository))

    assert result == SiteBuilds.read(client=client, site=SITE).result()
    assert result.status is CheckStatus.NEEDS_SETUP


def test_a_clone_no_plan_site_lists_has_no_builds_to_read(
    notes_repository: ScratchRepository,
):
    """
    Without a site there is nothing to judge.
    """
    result = PlanSiteBuildsCheck(client=PathAnsweringClient()).result(
        clone=clone_of(notes_repository)
    )

    assert result.status is CheckStatus.INFORMATIONAL
