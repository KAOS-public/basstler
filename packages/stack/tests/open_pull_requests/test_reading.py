"""
Tests for reading the open pull requests of a repository, and for the command that sorts
them.
"""

from __future__ import annotations

import json

import pytest

import basstler.pull_request_stack.command_line
from basstler.exit_codes import StackExitCode
from basstler.git.remote import Remote
from basstler.github.repository import PullRequestReference
from basstler.github.repository_access import PullRequestListState
from basstler.github.repository_details import RepositoryDetailsRead
from basstler.open_pull_requests.model import OpenPullRequest
from basstler.open_pull_requests.reading import OpenPileReader
from basstler.pull_request_stack.command_line import stack_app
from basstler.pull_request_stack.command_names import StackCommand
from basstler.text_file import TextFile

from basstler_testing.constants.stack import RemoteName
from basstler_testing.fork_checkout import UPSTREAM_BASE
from basstler_testing.github.recorded_client import RecordedGitHubClient

from ..pull_request_stack.listed_pull_requests import STACK_REPOSITORY
from .opened_pile import OpenedPile

FORGOTTEN = "forgotten"
"""
A branch no pull request is opened from.
"""


@pytest.fixture
def published(opened_pile: OpenedPile) -> OpenedPile:
    """
    :return: Two pull requests on a scratch fork, one of them on :data:`FORGOTTEN`,
        whose commits only the fork has under a reference.
    """
    opened_pile.write(branch=FORGOTTEN, start=UPSTREAM_BASE, files={"one": "one\n"})
    opened_pile.write(branch="child", start=FORGOTTEN, files={"two": "two\n"})
    opened_pile.write(branch="work", start=UPSTREAM_BASE, files={"three": "three\n"})
    checkout = opened_pile.checkout
    checkout.run_git("push", "--quiet", RemoteName.ORIGIN, FORGOTTEN)
    for one in (
        opened_pile.add_pull_request(branch="child", base=FORGOTTEN),
        opened_pile.add_pull_request(branch="work"),
    ):
        reference = PullRequestReference(
            repository=STACK_REPOSITORY, number=one.number
        ).head_reference
        checkout.run_git(
            "push", "--quiet", RemoteName.ORIGIN, f"{one.head.commit}:{reference}"
        )
    return opened_pile


def listed(pull_request: OpenPullRequest) -> dict[str, object]:
    """
    :param pull_request: An open pull request.
    :return: It as GitHub lists it, at the zero commit it was read at before a push.
    """
    entry = pull_request.to_json()
    for end in ("head", "base"):
        entry[end]["sha"] = "0" * 40
    return entry


def client_of(pile: OpenedPile) -> RecordedGitHubClient:
    """
    :param pile: Published pull requests.
    :return: A client listing them, with one check passed on every head.
    """
    details = RepositoryDetailsRead(repository=STACK_REPOSITORY)
    commits = f"/{STACK_REPOSITORY.api_path}/commits"
    check = {"name": "pytest", "conclusion": "success", "details_url": None}
    pages: dict[str, list[object]] = {
        PullRequestListState.OPEN.path_on(repository=STACK_REPOSITORY): [
            [listed(one) for one in pile.pull_requests]
        ]
    }
    for one in pile.pull_requests:
        commit = one.head.commit
        pages |= {
            f"{commits}/{commit}/check-runs?per_page=100": [{"check_runs": [check]}],
            f"{commits}/{commit}/status?per_page=100": [{"statuses": []}],
        }
    return RecordedGitHubClient(
        responses={
            details.path: {
                "default_branch": UPSTREAM_BASE,
                "fork": False,
                "private": False,
            }
        },
        pages=pages,
    )


def test_pull_requests_are_read_at_the_commits_fetched(published):
    """
    The listing may be older than the commits, which decide.
    """
    checkout = published.checkout
    branches_before = checkout.run_git("branch", "--list", "--verbose")

    pile = OpenPileReader(
        repository=STACK_REPOSITORY,
        client=client_of(published),
        remote=Remote(git=checkout.git, location=RemoteName.ORIGIN),
    ).read()

    assert [one.head for one in pile.pull_requests] == [
        one.head for one in published.pull_requests
    ]
    assert pile.pull_requests[0].base == published.pull_requests[0].base
    assert pile.default_branch.name == UPSTREAM_BASE
    assert checkout.run_git("branch", "--list", "--verbose") == branches_before


def test_the_command_writes_the_page_and_the_data(
    published, monkeypatch, tmp_path, capsys
):
    """
    Every open pull request is in both.
    """
    monkeypatch.setattr(
        basstler.pull_request_stack.command_line,
        "GitHubRestClient",
        lambda: client_of(published),
    )
    monkeypatch.chdir(published.checkout.project_root)
    page, data = tmp_path / "pile.html", tmp_path / "pile.json"

    status = stack_app(
        [
            StackCommand.SORT_OPEN,
            "--repository",
            STACK_REPOSITORY.full_name,
            "--page",
            page.as_posix(),
            "--data",
            data.as_posix(),
        ],
        result_action="return_value",
        exit_on_error=False,
    )

    assert status is StackExitCode.SUCCESS
    written = json.loads(TextFile(path=data).read())["pull_requests"]
    assert [entry["number"] for entry in written] == [
        one.number for one in published.pull_requests
    ]
    printed = capsys.readouterr().out
    for one in published.pull_requests:
        assert one.web_url in TextFile(path=page).read()
        assert one.title in printed
