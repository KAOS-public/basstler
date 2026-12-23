"""
Tests for reading the open pull requests, and for the command and the page it writes.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

import basstler.pull_request_stack.command_line
from basstler.exit_codes import StackExitCode
from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.github.repository import PullRequestReference
from basstler.github.repository_access import PullRequestListState
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.github.rest_models import RestPullRequestSummary
from basstler.pull_request_stack.command_line import stack_app
from basstler.pull_request_stack.command_names import StackCommand
from basstler.text_file import TextFile
from basstler.unstack.answer import Standing
from basstler.unstack.exceptions import PullRequestNotStackedError
from basstler.unstack.reading import OpenStacksReader

from basstler_testing.constants.stack import RemoteName
from basstler_testing.github.recorded_client import RecordedGitHubClient

from ..pull_request_stack.listed_pull_requests import STACK_REPOSITORY
from .opened_stack import OpenedStack, SampleBranch


@pytest.fixture
def published_stack(opened_stack: OpenedStack) -> OpenedStack:
    """
    :param opened_stack: A scratch repository.
    :return: It with a stack of three, the middle one needing nothing and the top one
        needing the bottom one, all of which the remote holds.
    """
    opened_stack.open(
        SampleBranch.CATALOGUE,
        SampleBranch.NEEDING_NOTHING,
        SampleBranch.TAKING_THE_FIXTURE,
    )
    checkout = opened_stack.checkout
    checkout.run_git("push", "--quiet", "--force", RemoteName.ORIGIN, SampleBranch.MAIN)
    for one in opened_stack.pull_requests:
        reference = PullRequestReference(
            repository=STACK_REPOSITORY, number=one.number
        ).head_reference
        checkout.run_git(
            "push", "--quiet", RemoteName.ORIGIN, f"{one.head.commit}:{reference}"
        )
    return opened_stack


def listed_before_a_push(pull_request: RestPullRequestSummary) -> dict[str, object]:
    """
    :param pull_request: An open pull request.
    :return: It as GitHub lists it, at the zero commit it was at before a push.
    """
    return replace(
        pull_request, head=replace(pull_request.head, commit="0" * 40)
    ).to_json()


def client_of(stack: OpenedStack) -> RecordedGitHubClient:
    """
    :param stack: Published pull requests.
    :return: A client listing them.
    """
    return RecordedGitHubClient(
        responses={
            RepositoryDetailsRead(repository=STACK_REPOSITORY).path: {
                "default_branch": SampleBranch.MAIN,
                "fork": False,
                "private": False,
            }
        },
        pages={
            PullRequestListState.OPEN.path_on(repository=STACK_REPOSITORY): [
                [listed_before_a_push(one) for one in stack.pull_requests]
            ]
        },
    )


@pytest.fixture
def run_stands_alone(published_stack: OpenedStack, monkeypatch: pytest.MonkeyPatch):
    """
    :param published_stack: The repository asked about.
    :param monkeypatch: pytest's patcher.
    :return: Runs the command in its checkout with more words.
    """
    monkeypatch.setattr(
        basstler.pull_request_stack.command_line,
        "GitHubRestClient",
        lambda: client_of(published_stack),
    )
    monkeypatch.chdir(published_stack.checkout.project_root)
    return lambda *words: stack_app(
        [
            StackCommand.STANDS_ALONE,
            "--repository",
            STACK_REPOSITORY.full_name,
            *words,
        ],
        result_action="return_value",
        exit_on_error=False,
    )


# %% reading


def test_pull_requests_are_read_at_the_commits_fetched(published_stack: OpenedStack):
    """
    The listing may be older than the commits, which decide; no branch moves.
    """
    checkout = published_stack.checkout
    branches_before = checkout.run_git("branch", "--list", "--verbose")

    stacks = OpenStacksReader(
        repository=STACK_REPOSITORY,
        client=client_of(published_stack),
        remote=Remote(git=checkout.git, location=RemoteName.ORIGIN),
    ).read()

    assert [one.head for one in stacks.pull_requests] == [
        one.head for one in published_stack.pull_requests
    ]
    assert stacks.default_branch_commit == published_stack.stacks.default_branch_commit
    assert checkout.run_git("branch", "--list", "--verbose") == branches_before


def test_a_clone_without_old_commits_gets_them(
    published_stack: OpenedStack, tmp_path: Path
):
    """
    Where a branch left another is unknown while the commits before are missing.
    """
    checkout = published_stack.checkout
    checkout.run_git("checkout", "--quiet", SampleBranch.MAIN)
    published_stack.write(branch=SampleBranch.DIMMED_LAMP)
    checkout.run_git("push", "--quiet", RemoteName.ORIGIN, SampleBranch.MAIN)
    origin = checkout.run_git("remote", "get-url", RemoteName.ORIGIN)
    shallow = tmp_path / "shallow"
    checkout.run_git(
        "clone",
        "--quiet",
        "--depth=1",
        "--branch",
        SampleBranch.MAIN,
        origin,
        shallow.as_posix(),
    )

    stacks = OpenStacksReader(
        repository=STACK_REPOSITORY,
        client=client_of(published_stack),
        remote=Remote(
            git=GitCommandRunner(working_directory=shallow), location=RemoteName.ORIGIN
        ),
    ).read()

    assert [
        (one.own_change.base_commit, one.own_change.head_commit)
        for one in stacks.stacked
    ] == [
        (one.own_change.base_commit, one.own_change.head_commit)
        for one in published_stack.stacks.stacked
    ]


# %% the command


def test_the_command_writes_what_each_needs(run_stands_alone, tmp_path: Path):
    """
    The one needing nothing can go now, the one above it needs only the bottom one.
    """
    page, data = tmp_path / "unstack.html", tmp_path / "unstack.json"

    status = run_stands_alone("--page", page.as_posix(), "--data", data.as_posix())

    assert status is StackExitCode.SUCCESS
    written = json.loads(TextFile(path=data).read())
    assert [
        (one["number"], one["standing"], one["needed"], one["needed_by_name"])
        for one in written["pull_requests"]
    ] == [
        (2, Standing.UNTESTED.name, [], []),
        (3, Standing.NEEDS_OTHERS.name, [1], [1]),
    ]
    assert written["order"] == [2]
    assert Standing.NEEDS_OTHERS.value in TextFile(path=page).read()


def test_one_pull_request_can_be_asked_about(run_stands_alone, tmp_path: Path):
    """
    Nothing is said of the others.
    """
    data = tmp_path / "unstack.json"

    run_stands_alone("--pull-request", "3", "--data", data.as_posix())

    written = json.loads(TextFile(path=data).read())
    assert [one["number"] for one in written["pull_requests"]] == [3]


def test_a_pull_request_on_no_other_is_refused(run_stands_alone):
    """
    The bottom one waits for nobody, so there is nothing to take apart.
    """
    with pytest.raises(PullRequestNotStackedError):
        run_stands_alone("--pull-request", "1")
