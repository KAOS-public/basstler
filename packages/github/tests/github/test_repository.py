"""
Tests for github/repository.py: reading a GitHub repository out of a reference or a
remote URL.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand, RemoteAction
from basstler.github.repository import (
    NewTokenPage,
    GitHubAddress,
    IssueReference,
    MalformedRepositoryError,
    PullRequestReference,
    Repository,
    ReviewerInvolvement,
)

GITHUB_HOST = urlsplit(GitHubAddress.WEB).hostname
"""
The bare host an SSH remote names GitHub by.
"""

REPOSITORY = Repository(owner="an-owner", name="a-repository")
"""
The repository every well-formed reference and remote URL in these tests names.
"""

BRANCH = Branch(repository=REPOSITORY, name="main")
"""
The branch the page and path tests address.
"""

WORKFLOW = Path(".github/workflows/a-workflow.yml")
"""
The workflow the page and path tests address.
"""

# %% repository references


def test_repository_splits_a_reference_into_owner_and_name():
    """
    Repository splits a reference into owner and name.
    """
    assert Repository.parse(text=REPOSITORY.full_name) == REPOSITORY


def test_repository_round_trips_through_the_form_github_uses():
    """
    Repository round trips through the form github uses.
    """
    assert str(Repository.parse(text=REPOSITORY.full_name)) == REPOSITORY.full_name


@pytest.mark.parametrize(
    ("full_name", "is_same"),
    [
        (REPOSITORY.full_name.upper(), True),
        (f"{REPOSITORY.owner.upper()}/{REPOSITORY.name}", True),
        (f"{REPOSITORY.full_name}-of-another-name", False),
    ],
)
def test_a_repository_is_the_same_one_in_any_letter_case(full_name: str, is_same: bool):
    """
    GitHub finds a repository in any letter case, so lists and lookups do too.
    """
    other = Repository.parse(text=full_name)

    assert (other == REPOSITORY) is is_same
    assert (other in {REPOSITORY}) is is_same


def test_a_repository_keeps_the_spelling_it_was_named_in():
    """
    Comparing names regardless of letter case leaves the name shown as written.
    """
    spelling = REPOSITORY.full_name.upper()

    assert Repository.parse(text=spelling).full_name == spelling


@pytest.mark.parametrize("malformed", ["no-separator", "/no-owner", "no-name/"])
def test_repository_rejects_a_reference_that_is_not_owner_and_name(malformed: str):
    """
    A half-parsed reference would silently target the wrong repository.
    """
    with pytest.raises(MalformedRepositoryError):
        Repository.parse(text=malformed)


@pytest.mark.parametrize(
    "url",
    [
        f"{GitHubAddress.WEB}/{REPOSITORY.full_name}.git",
        f"{GitHubAddress.WEB}/{REPOSITORY.full_name}",
        f"{GitHubAddress.WEB}/{REPOSITORY.full_name}.git/",
        f"git@{GITHUB_HOST}:{REPOSITORY.full_name}.git",
        f"http://127.0.0.1:41729/git/{REPOSITORY.full_name}",
    ],
)
def test_repository_reads_the_owner_and_name_from_a_remote_url(url: str):
    """
    Every shape a fork remote takes names the same repository.

    A cloud session reaches GitHub through a local proxy, so the URL it sees shares
    neither host nor scheme with the one a laptop clone has.
    """
    assert Repository.from_remote_url(url=url) == REPOSITORY


@pytest.mark.parametrize("malformed", ["", f"{GitHubAddress.WEB}/only-one-segment"])
def test_repository_rejects_a_remote_url_naming_no_repository(malformed: str):
    """
    A remote URL naming no owner and name is refused.
    """
    with pytest.raises(MalformedRepositoryError):
        Repository.from_remote_url(url=malformed)


def test_a_refused_remote_url_is_named_without_its_credential():
    """
    The refusal shows which address names no repository, never the token in it.
    """
    token = "a-token-of-no-known-shape"
    with pytest.raises(MalformedRepositoryError) as refusal:
        Repository.from_remote_url(
            url=f"https://user:{token}@{GITHUB_HOST}/only-one-segment"
        )

    assert f"{GITHUB_HOST}/only-one-segment" in str(refusal.value)
    assert token not in str(refusal.value)


def test_a_named_repository_is_taken_as_named(tmp_path: Path):
    """
    A named repository is taken as named.
    """
    assert (
        Repository.from_name_or_remote(
            name=REPOSITORY.full_name, git=GitCommandRunner(working_directory=tmp_path)
        )
        == REPOSITORY
    )


def test_without_a_name_the_remote_s_repository_is_meant(tmp_path: Path):
    """
    Without a name the remote s repository is meant.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    git.run(GitSubcommand.REMOTE, RemoteAction.ADD, "a-remote", REPOSITORY.clone_url)
    assert (
        Repository.from_name_or_remote(name=None, git=git, remote="a-remote")
        == REPOSITORY
    )


# %% clone roots


@pytest.mark.parametrize(
    "url",
    [
        f"git@{GITHUB_HOST}:{REPOSITORY.full_name}.git",
        REPOSITORY.clone_url_under(root=GitHubAddress.SSH),
    ],
)
def test_an_ssh_remote_s_repositories_are_reached_over_ssh(url: str):
    """
    Both ways git writes an SSH address keep other repositories on SSH.
    """
    assert GitHubAddress.clone_root_for(remote_url=url) is GitHubAddress.SSH


@pytest.mark.parametrize(
    "url",
    [
        REPOSITORY.clone_url,
        f"http://127.0.0.1:41729/git/{REPOSITORY.full_name}",
    ],
)
def test_any_other_remote_s_repositories_are_reached_over_https(url: str):
    """
    A cloud session's local proxy keeps reaching other repositories over HTTPS.
    """
    assert GitHubAddress.clone_root_for(remote_url=url) is GitHubAddress.WEB


# %% pages


def test_a_workflow_run_url_is_the_run_s_page_under_the_repository_s_actions():
    """
    A workflow run url is the run s page under the repository s actions.
    """
    assert REPOSITORY.workflow_run_url(run=7) == f"{REPOSITORY.url}/actions/runs/7"


def test_an_issue_is_referred_to_by_its_repository_and_number():
    """
    In the form GitHub links.
    """
    issue = IssueReference(repository=Repository(owner="acme", name="parts"), number=12)

    assert issue.short_reference == "acme/parts#12"


def test_the_settings_url_is_the_settings_page_under_the_repository():
    """
    The settings page is under the repository's page.
    """
    assert REPOSITORY.settings_url == f"{REPOSITORY.url}/settings"


def test_the_new_actions_secret_form_is_under_the_repository_s_settings():
    """
    The new Actions secret form is the repository's secrets settings page.
    """
    assert REPOSITORY.new_actions_secret_url == (
        f"{REPOSITORY.settings_url}/secrets/actions/new"
    )


def test_the_actions_settings_page_is_under_the_repository_s_settings():
    """
    The actions settings page is under the repository s settings.
    """
    assert REPOSITORY.actions_settings_url == f"{REPOSITORY.settings_url}/actions"


def test_a_workflow_s_page_lists_its_runs_under_the_repository_s_actions():
    """
    A workflow s page lists its runs under the repository s actions.
    """
    assert (
        REPOSITORY.workflow_page_url(workflow=WORKFLOW)
        == f"{REPOSITORY.url}/actions/workflows/{WORKFLOW.name}"
    )


def test_a_branch_is_moved_under_the_git_references_path():
    """
    A branch is moved under the git references path.
    """
    assert REPOSITORY.branch_update_path(branch=BRANCH) == (
        f"{REPOSITORY.git_references_path}/heads/{BRANCH.name}"
    )


def test_a_file_s_page_is_under_its_branch():
    """
    A file s page is under its branch.
    """
    assert REPOSITORY.file_url(branch=BRANCH, file_path="a/b.md") == (
        f"{REPOSITORY.url}/blob/{BRANCH.name}/a/b.md"
    )


def test_the_compare_page_of_a_branch_on_the_same_repository_names_it_alone():
    """
    The compare page of a branch on the same repository names it alone.
    """
    assert REPOSITORY.compare_url(
        branches=BaseAndHead(
            base=BRANCH, head=Branch(repository=REPOSITORY, name="topic")
        )
    ) == (f"{REPOSITORY.url}/compare/{BRANCH.name}...topic")


def test_the_compare_page_of_a_branch_on_a_fork_names_its_owner():
    """
    The compare page of a branch on a fork names its owner.
    """
    fork = Repository(owner="a-forker", name=REPOSITORY.name)
    assert REPOSITORY.compare_url(
        branches=BaseAndHead(base=BRANCH, head=Branch(repository=fork, name="topic"))
    ) == (f"{REPOSITORY.url}/compare/{BRANCH.name}...a-forker:topic")


def test_a_token_form_is_under_github_s_web_root():
    """
    A token form is under github s web root.
    """
    assert NewTokenPage.FINE_GRAINED.url == (
        f"{GitHubAddress.WEB}/{NewTokenPage.FINE_GRAINED}"
    )


# %% branches of a repository


def test_a_branch_on_its_pull_request_s_repository_is_named_alone():
    """
    A branch on its pull request s repository is named alone.
    """
    branch = Branch(repository=REPOSITORY, name="topic")
    assert REPOSITORY.head_name(head=branch) == branch.name


def test_a_branch_on_a_fork_is_named_under_the_fork_s_owner():
    """
    A branch on a fork is named under the fork s owner.
    """
    branch = Branch(
        repository=Repository(owner="a-forker", name=REPOSITORY.name), name="topic"
    )
    assert REPOSITORY.head_name(head=branch) == "a-forker:topic"


def test_a_branch_s_label_names_it_under_its_repository_s_owner():
    """
    A branch s label names it under its repository s owner.
    """
    branch = Branch(
        repository=Repository(owner="a-forker", name=REPOSITORY.name), name="topic"
    )
    assert branch.repository.branch_label(branch=branch) == "a-forker:topic"


# %% names holding characters an address gives a meaning


@pytest.mark.parametrize(
    "address_of_branch",
    [
        lambda branch: REPOSITORY.file_url(branch=branch, file_path="a.md"),
        lambda branch: REPOSITORY.compare_url(
            branches=BaseAndHead(base=branch, head=BRANCH)
        ),
        lambda branch: REPOSITORY.compare_url(
            branches=BaseAndHead(base=BRANCH, head=branch)
        ),
        lambda branch: REPOSITORY.compare_path(base=branch.name),
        lambda branch: REPOSITORY.branch_reference_path(branch=branch),
        lambda branch: REPOSITORY.matching_branch_references_path(branch=branch),
        lambda branch: REPOSITORY.branch_update_path(branch=branch),
        lambda branch: REPOSITORY.contents_path(file_path="a.md", revision=branch.name),
    ],
)
@pytest.mark.parametrize("branch_name", ["fix/issue#2", "50%25-done", "größe"])
def test_an_address_of_a_branch_carries_its_whole_name(address_of_branch, branch_name):
    """
    The name is encoded, so no character of it ends the path or the query early and it
    decodes to the branch it names.
    """
    address = urlsplit(
        address_of_branch(Branch(repository=REPOSITORY, name=branch_name))
    )

    assert address.fragment == ""
    assert f"{address.path}{address.query}".isascii()
    assert branch_name in unquote(f"{address.path}?{address.query}")


def test_a_contents_path_carries_the_whole_file_path_and_revision():
    """
    A file or a branch whose name an address would cut short is still the one read.
    """
    assert REPOSITORY.contents_path(
        file_path="notes/größe #2.md", revision=UnresolvedRevision(expression="a&b+c")
    ) == (
        f"repos/{REPOSITORY.full_name}/contents/notes/gr%C3%B6%C3%9Fe%20%232.md"
        "?ref=a%26b%2Bc"
    )


# %% REST paths


def test_a_file_s_contents_path_reads_it_at_a_revision():
    """
    A file s contents path reads it at a revision.
    """
    assert REPOSITORY.contents_path(
        file_path="a/b.yml", revision=UnresolvedRevision(expression="abc123")
    ) == (f"repos/{REPOSITORY.full_name}/contents/a/b.yml?ref=abc123")


def test_a_file_s_contents_path_without_a_revision_writes_it():
    """
    A file s contents path without a revision writes it.
    """
    assert REPOSITORY.contents_path(file_path="a/b.yml") == (
        f"repos/{REPOSITORY.full_name}/contents/a/b.yml"
    )


def test_an_actions_secret_s_path_is_below_the_repository_s_secrets():
    """
    An actions secret s path is below the repository s secrets.
    """
    assert REPOSITORY.actions_secret_path(secret="A_SECRET") == (
        f"repos/{REPOSITORY.full_name}/actions/secrets/A_SECRET"
    )


def test_the_git_references_path_creates_references():
    """
    The git references path creates references.
    """
    assert REPOSITORY.git_references_path == f"repos/{REPOSITORY.full_name}/git/refs"


def test_a_branch_s_reference_path_is_below_the_git_reference_api():
    """
    A branch s reference path is below the git reference api.
    """
    assert REPOSITORY.branch_reference_path(branch=BRANCH) == (
        f"repos/{REPOSITORY.full_name}/git/ref/heads/{BRANCH.name}"
    )


def test_the_actions_permissions_path_is_below_the_repository_s_actions():
    """
    The actions permissions path is below the repository s actions.
    """
    assert REPOSITORY.actions_permissions_path == (
        f"repos/{REPOSITORY.full_name}/actions/permissions"
    )


def test_a_workflow_s_path_is_below_the_repository_s_workflows():
    """
    A workflow s path is below the repository s workflows.
    """
    assert REPOSITORY.workflow_resource_path(workflow=WORKFLOW) == (
        f"repos/{REPOSITORY.full_name}/actions/workflows/{WORKFLOW.name}"
    )


def test_a_workflow_s_dispatch_path_is_below_its_own_path():
    """
    A workflow s dispatch path is below its own path.
    """
    assert REPOSITORY.workflow_dispatch_path(workflow=WORKFLOW) == (
        f"{REPOSITORY.workflow_resource_path(workflow=WORKFLOW)}/dispatches"
    )


@pytest.mark.parametrize("involvement", list(ReviewerInvolvement))
def test_the_reviewer_s_pull_request_search_finds_open_ones_on_the_repository(
    involvement: ReviewerInvolvement,
):
    """
    The search asks for the repository's open pull requests the credential's account
    takes part in reviewing that way.
    """
    address = urlsplit(
        REPOSITORY.reviewer_pull_request_search_path(involvement=involvement)
    )

    assert address.path == "search/issues"
    assert parse_qs(address.query)["q"] == [
        f"repo:{REPOSITORY.full_name} is:pr is:open {involvement}:@me"
    ]


def test_a_job_log_path_is_the_one_the_actions_api_serves_it_from():
    """
    A job log path is the one the actions api serves it from.
    """
    assert (
        REPOSITORY.job_log_path(job=7)
        == f"repos/{REPOSITORY.full_name}/actions/jobs/7/logs"
    )


def test_a_comment_s_edit_path_is_below_the_repository_s_issue_comments():
    """
    A comment s edit path is below the repository s issue comments.
    """
    assert (
        REPOSITORY.issue_comment_path(comment=7)
        == f"repos/{REPOSITORY.full_name}/issues/comments/7"
    )


# %% pull request references


def test_a_pull_request_s_api_url_is_the_one_the_pulls_api_serves_it_from():
    """
    A pull request s api url is the one the pulls api serves it from.
    """
    reference = PullRequestReference(repository=REPOSITORY, number=7)
    assert reference.api_url == (
        f"https://api.github.com/repos/{REPOSITORY.full_name}/pulls/7"
    )
