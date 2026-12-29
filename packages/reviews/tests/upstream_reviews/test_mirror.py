"""
Tests for the fork's mirror of upstream reviews: the comment it keeps, the run that
publishes it, and the refreshes a session pushes to start that run.

The refreshes run against a real git remote - a bare repository standing in for the
fork - so pushing a refresh is exercised as git commands.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest

import basstler.upstream_reviews.mirror.refresh
from basstler.directory_tree import DirectoryTree
from basstler.git.branch import Branch
from basstler.git.commit import GitCommit
from basstler.git.environment import GitVariable
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.issue import IssueComment, IssueCommentEdit
from basstler.github.query_documents import GraphQLDocument
from basstler.github.repository import HasRepository, PullRequestReference
from basstler.upstream_reviews.action.branch import (
    ActionBranch,
    ActionFile,
    ActionInstallation,
)
from basstler.upstream_reviews.exceptions import (
    ActionRunNotStarted,
    ForkPullRequestNotFound,
)
from basstler.upstream_reviews.mirror.__main__ import MirrorExitCode, main
from basstler.upstream_reviews.mirror.post import UpstreamReviewsPost
from basstler.upstream_reviews.mirror.publication import MirrorPublication
from basstler.upstream_reviews.mirror.refresh import (
    MirrorRefresh,
    MirrorRefreshes,
    MirrorRunStart,
)
from basstler.upstream_reviews.mirror.target import (
    ForkPullRequestTarget,
    NumberedForkPullRequest,
    OpenPullRequestOfBranch,
)
from basstler.upstream_reviews.readers import UpstreamPullRequestReader
from basstler.upstream_reviews.request import UpstreamReadRequest

from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.upstream_reviews.replay import (
    RecordedJobLog,
    RecordedResponse,
    RecordedRestResponse,
    ReplayingClient,
    ReplayingJobOutputReader,
)
from .test_action import (
    BRANCH_OR_TAG,
    FORK,
    Fork,
    ListedRuns,
    SteppedClock,
    git,
    run,
)
from .test_command_line import (
    RECORDED_PULL_REQUEST_NUMBER,
    UPSTREAM,
    Example,
    failing_job_identifier,
)

FORK_PULL_REQUEST = PullRequestReference(repository=FORK, number=42)
"""
The fork pull request whose upstream review is mirrored.
"""

OTHER_FORK_PULL_REQUEST = PullRequestReference(repository=FORK, number=43)
"""
A second fork pull request, refreshed at the same time.
"""

RUN = 7
"""
The mirror run that publishes.
"""

REFRESH = MirrorRefresh(UPSTREAM, FORK_PULL_REQUEST)
"""
What every refresh here asks for.
"""

# %% the comment


def test_the_comment_reads_back_as_the_post_it_was_written_from():
    """
    The comment reads back as the post it was written from.
    """
    post = UpstreamReviewsPost(mirrored="By run 7.", report="## Checks\n\nAll passed.")

    assert UpstreamReviewsPost.from_markdown(markdown=post.markdown) == post


# %% the fork pull request a command is pointed at


def test_a_number_given_is_the_pull_request():
    """
    A number given is the pull request.
    """
    target = ForkPullRequestTarget.from_command_line(
        fork=FORK, pull_request=FORK_PULL_REQUEST.number, branch=None
    )

    assert target == NumberedForkPullRequest(pull_request=FORK_PULL_REQUEST)
    assert target.find(github=RecordedGitHubClient()) == FORK_PULL_REQUEST


def test_a_branch_given_without_a_number_names_its_open_pull_request():
    """
    A branch given without a number names its open pull request.
    """
    target = ForkPullRequestTarget.from_command_line(
        fork=FORK, pull_request=None, branch=Example.BRANCH
    )

    assert target == OpenPullRequestOfBranch(
        branch=Branch(repository=FORK, name=Example.BRANCH)
    )


def test_a_branch_names_its_open_pull_request():
    """
    A branch names its open pull request.
    """
    path = FORK.open_pull_requests_from_branch_path(branch=Example.BRANCH)
    github = RecordedGitHubClient(
        pages={path: [[{"number": FORK_PULL_REQUEST.number}]]}
    )

    target = OpenPullRequestOfBranch(
        branch=Branch(repository=FORK, name=Example.BRANCH)
    )

    assert target.find(github=github) == FORK_PULL_REQUEST


def test_a_branch_without_an_open_pull_request_is_refused_by_name():
    """
    A branch without an open pull request is refused by name.
    """
    path = FORK.open_pull_requests_from_branch_path(branch=Example.BRANCH)
    github = RecordedGitHubClient(pages={path: [[]]})
    branch = Branch(repository=FORK, name=Example.BRANCH)

    with pytest.raises(ForkPullRequestNotFound) as raised:
        OpenPullRequestOfBranch(branch=branch).find(github=github)

    assert raised.value.branch == branch


def test_a_target_naming_neither_a_number_nor_a_branch_is_refused():
    """
    A target naming neither a number nor a branch is refused.
    """
    with pytest.raises(ForkPullRequestNotFound) as raised:
        ForkPullRequestTarget.from_command_line(
            fork=FORK, pull_request=None, branch=None
        )

    assert raised.value.branch is None


# %% the run publishing it


def fork_pull_request_commented(*comments: str) -> RecordedGitHubClient:
    """
    :param comments: The bodies of the comments already on the fork pull request.
    :return: A fork whose pull request is opened from the recorded branch.
    """
    return RecordedGitHubClient(
        responses={
            FORK.pull_request_path(number=FORK_PULL_REQUEST.number): (
                RecordedRestResponse.PULL_REQUEST.load()
            )
        },
        pages={
            FORK.issue_comments_path(number=FORK_PULL_REQUEST.number): [
                [
                    {
                        "id": identifier,
                        "body": body,
                        "updated_at": "2026-12-05T10:00:00Z",
                        "html_url": FORK_PULL_REQUEST.url,
                    }
                    for identifier, body in enumerate(comments, start=1)
                ]
            ]
        },
    )


def contributed_upstream() -> ReplayingClient:
    """:return: An upstream holding the recorded pull request opened from the branch."""
    return ReplayingClient(
        responses=[
            RecordedResponse.BRANCH_PULL_REQUESTS.load(),
            RecordedResponse.PULL_REQUEST_PAGE_ONE.load(),
            RecordedResponse.PULL_REQUEST_PAGE_TWO.load(),
        ]
    )


def failed_jobs() -> ReplayingJobOutputReader:
    """:return: Jobs whose logs this credential may read."""
    return ReplayingJobOutputReader(
        logs={failing_job_identifier(): RecordedJobLog.FAILED_JOB.load()}
    )


def publication(
    github: RecordedGitHubClient, upstream: ReplayingClient
) -> MirrorPublication:
    """:return: The run mirroring :data:`REFRESH`."""
    return MirrorPublication(
        fork=FORK,
        refresh=REFRESH,
        run=RUN,
        github=github,
        graphql=upstream,
        failed_jobs=failed_jobs(),
    )


def the_direct_report() -> str:
    """:return: The report a direct read of the recorded pull request renders."""
    reader = UpstreamPullRequestReader(
        client=ReplayingClient(
            responses=[
                RecordedResponse.PULL_REQUEST_PAGE_ONE.load(),
                RecordedResponse.PULL_REQUEST_PAGE_TWO.load(),
            ]
        ),
        upstream_repository=UPSTREAM,
        fork_owner=Example.FORK_OWNER,
    )
    return UpstreamReadRequest(
        upstream=UPSTREAM,
        fork_owner=Example.FORK_OWNER,
        pull_request=RECORDED_PULL_REQUEST_NUMBER,
        branch=None,
        failure_logs=True,
    ).report(reader=reader, failed_jobs=failed_jobs(), include_resolved=False)


def test_the_first_run_posts_the_upstream_report_with_its_failure_logs():
    """
    The first run posts the upstream report with its failure logs.
    """
    github = fork_pull_request_commented()

    post = publication(github, contributed_upstream()).publish()

    assert post.report == the_direct_report()
    assert github.writes == [
        IssueComment(repository=FORK, number=FORK_PULL_REQUEST.number, body=post)
    ]


def test_the_comment_names_the_run_and_the_fork_branch_s_commit():
    """
    The comment names the run and the fork branch s commit.
    """
    pull_request = RecordedRestResponse.PULL_REQUEST.load()

    post = publication(fork_pull_request_commented(), contributed_upstream()).publish()

    assert post.mirrored == (
        f"By [run {RUN}]({FORK.workflow_run_url(run=RUN)}), "
        f"at `{pull_request['head']['sha']}` of `{pull_request['head']['ref']}`."
    )


def test_a_later_run_edits_the_comment_in_place():
    """
    A later run edits the comment in place.
    """
    earlier = UpstreamReviewsPost(mirrored="By run 6.", report="Earlier.")
    github = fork_pull_request_commented("Unrelated.", earlier.markdown)

    post = publication(github, contributed_upstream()).publish()

    assert github.writes == [IssueCommentEdit(repository=FORK, comment=2, body=post)]


def test_a_branch_never_contributed_has_nothing_mirrored():
    """
    A branch never contributed has nothing mirrored.
    """
    github = fork_pull_request_commented()
    upstream = ReplayingClient(
        responses=[RecordedResponse.BRANCH_PULL_REQUESTS_NONE.load()]
    )

    assert publication(github, upstream).publish() is None
    assert github.writes == []


def test_what_a_reviewer_has_not_submitted_is_not_mirrored():
    """
    A reviewer's own token reads the reviewer's drafts too: a pending review, a reply in
    it and a thread it starts.

    The comment is the one written without them.
    """
    posts = [
        publication(
            fork_pull_request_commented(),
            ReplayingClient(
                responses=[RecordedResponse.BRANCH_PULL_REQUESTS.load(), page.load()]
            ),
        ).publish()
        for page in (
            RecordedResponse.PULL_REQUEST_WITH_DRAFTS,
            RecordedResponse.PULL_REQUEST_WITHOUT_CHECKS,
        )
    ]

    with_drafts, without_drafts = posts
    assert with_drafts == without_drafts


def test_the_read_asks_which_review_comments_are_not_submitted():
    """
    Without the answer to it, a draft would read as a comment everyone can see.
    """
    _, _, asked_of_comments = GraphQLDocument.REVIEW_THREADS_PAGE.read().partition(
        "comments("
    )

    assert "state" in asked_of_comments.split()


# %% the refreshes a session pushes


def refreshes(fork: Fork) -> MirrorRefreshes:
    """:return: The refreshes of the bare fork's mirror."""
    return MirrorRefreshes(fork=FORK, action_branch=fork.branch, upstream=UPSTREAM)


def refresh_files(
    fork: Fork, fork_pull_request: PullRequestReference
) -> dict[str, str]:
    """:return: Every file on the pull request's refresh branch, by path."""
    branch = ActionBranch.name_refresh_branch(fork_pull_request=fork_pull_request)
    names = git(
        fork.remote,
        GitSubcommand.LIST_TREE,
        GitOption.RECURSIVE,
        GitOption.NAME_ONLY,
        branch,
    ).split()
    return {
        name: git(fork.remote, GitSubcommand.SHOW, f"{branch}:{name}") for name in names
    }


def test_a_refresh_is_pushed_on_its_pull_request_s_branch_beside_the_workflows(fork):
    """
    A refresh is pushed on its pull request s branch beside the workflows.
    """
    installation = ActionInstallation(branch_or_tag=BRANCH_OR_TAG)
    installation.install(branch=fork.branch)

    pushed = refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])

    files = refresh_files(fork, FORK_PULL_REQUEST)
    assert (
        MirrorRefresh.from_json(
            data=json.loads(files.pop(ActionFile.REFRESH)),
            read=HasRepository(repository=FORK),
        )
        == REFRESH
    )
    assert files == installation.files
    assert pushed == {
        FORK_PULL_REQUEST: GitCommit(
            object_hash=git(
                fork.remote,
                GitSubcommand.REVISION_PARSE,
                ActionBranch.name_refresh_branch(fork_pull_request=FORK_PULL_REQUEST),
            )
        )
    }


def test_a_refresh_leaves_the_action_branch_as_installed(fork):
    """
    A refresh leaves the action branch as installed.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    installed = git(fork.remote, GitSubcommand.REVISION_PARSE, ActionBranch.NAME)

    refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])

    assert (
        git(fork.remote, GitSubcommand.REVISION_PARSE, ActionBranch.NAME) == installed
    )


def test_a_new_refresh_replaces_one_still_on_the_branch(fork, monkeypatch):
    """
    The run of the earlier refresh may not have deleted its branch yet.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    monkeypatch.setenv(GitVariable.COMMITTER_DATE, "2000-01-01T00:00:00Z")
    first = refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])
    monkeypatch.delenv(GitVariable.COMMITTER_DATE)

    second = refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])

    assert second[FORK_PULL_REQUEST] != first[FORK_PULL_REQUEST]
    assert (
        git(
            fork.remote,
            GitSubcommand.REVISION_PARSE,
            ActionBranch.name_refresh_branch(fork_pull_request=FORK_PULL_REQUEST),
        )
        == second[FORK_PULL_REQUEST].object_hash
    )


def test_each_pull_request_is_refreshed_once_on_a_branch_of_its_own(fork):
    """
    Each pull request is refreshed once on a branch of its own.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)

    pushed = refreshes(fork).send(
        fork_pull_requests=[
            FORK_PULL_REQUEST,
            OTHER_FORK_PULL_REQUEST,
            FORK_PULL_REQUEST,
        ]
    )

    assert list(pushed) == [FORK_PULL_REQUEST, OTHER_FORK_PULL_REQUEST]
    assert {
        ActionBranch.name_refresh_branch(fork_pull_request=FORK_PULL_REQUEST),
        ActionBranch.name_refresh_branch(fork_pull_request=OTHER_FORK_PULL_REQUEST),
    } <= set(fork.branches())


def test_a_fork_without_the_action_is_sent_no_refresh(fork):
    """
    A fork without the action is sent no refresh.
    """
    assert refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST]) == {}
    assert fork.branches() == ["main"]


def test_an_action_installed_before_the_mirror_is_sent_no_refresh(fork):
    """
    An action installed before the mirror is sent no refresh.
    """
    installation = ActionInstallation(branch_or_tag=BRANCH_OR_TAG)
    fork.branch.write(
        files={
            path: text
            for path, text in installation.files.items()
            if path is not ActionFile.MIRROR_WORKFLOW
        },
        message="Install the Action before the mirror",
    )

    assert refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST]) == {}
    assert (
        ActionBranch.name_refresh_branch(fork_pull_request=FORK_PULL_REQUEST)
        not in fork.branches()
    )


# %% the run a refresh starts


def test_the_run_started_for_the_refresh_is_found(fork):
    """
    The run started for the refresh is found.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    commit = refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])[
        FORK_PULL_REQUEST
    ]
    runs = ListedRuns(
        runs=[run(GitCommit(object_hash="another-commit"), None), run(commit, None)]
    )

    started = MirrorRunStart(
        refreshes=refreshes(fork), fork_pull_request=FORK_PULL_REQUEST, runs=runs
    ).started_run(commit=commit)

    assert started.web_url == FORK.workflow_run_url(run=7)


@dataclass(kw_only=True)
class RunsListedFromTheSecondLook(ListedRuns):
    """
    Lists no run at the first look, as GitHub does before it started one.
    """

    def get(self, *, path: str) -> Any:
        """:return: The listing."""
        listing = super().get(path=path)
        return listing if len(self.paths) > 1 else {"workflow_runs": []}


def test_a_run_that_starts_during_the_wait_is_found(fork):
    """
    A run that is not listed at the first look is found at a later one, with the real
    clock.
    """
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    commit = refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])[
        FORK_PULL_REQUEST
    ]

    started = MirrorRunStart(
        refreshes=refreshes(fork),
        fork_pull_request=FORK_PULL_REQUEST,
        runs=RunsListedFromTheSecondLook(runs=[run(commit, None)]),
        poll_interval=timedelta(0),
    ).started_run(commit=commit)

    assert started.web_url == FORK.workflow_run_url(run=7)


def test_a_refresh_no_run_started_for_is_given_up_on_after_twenty_seconds(
    fork, monkeypatch
):
    """
    A refresh no run started for is given up on after twenty seconds.
    """
    monkeypatch.setattr(
        basstler.upstream_reviews.mirror.refresh, "time", SteppedClock()
    )
    ActionInstallation(branch_or_tag=BRANCH_OR_TAG).install(branch=fork.branch)
    commit = refreshes(fork).send(fork_pull_requests=[FORK_PULL_REQUEST])[
        FORK_PULL_REQUEST
    ]
    start = MirrorRunStart(
        refreshes=refreshes(fork),
        fork_pull_request=FORK_PULL_REQUEST,
        runs=ListedRuns(runs=[]),
    )

    with pytest.raises(ActionRunNotStarted) as raised:
        start.started_run(commit=commit)

    assert raised.value.waited == start.start_allowance.total_seconds()


def test_refreshing_a_fork_without_the_mirror_says_how_to_install_it(fork, capsys):
    """
    Refreshing a fork without the mirror says how to install it.
    """
    status = main(
        [
            "refresh",
            "--fork",
            str(FORK),
            "--upstream",
            str(UPSTREAM),
            "--pull-request",
            str(FORK_PULL_REQUEST.number),
            "--project-root",
            str(fork.clone),
        ]
    )

    assert status is MirrorExitCode.ACTION_UNAVAILABLE
    assert ActionBranch.install_command in capsys.readouterr().err


def test_refreshing_a_fork_that_cannot_be_reached_does_not_say_to_install_the_mirror(
    fork, capsys
):
    """
    Whether an unreachable fork has the mirror is not known, so git's failure is told.
    """
    DirectoryTree(root=fork.remote).remove()

    status = main(
        [
            "refresh",
            "--fork",
            str(FORK),
            "--upstream",
            str(UPSTREAM),
            "--pull-request",
            str(FORK_PULL_REQUEST.number),
            "--project-root",
            str(fork.clone),
        ]
    )

    assert status is MirrorExitCode.GIT_COMMAND_FAILED
    assert ActionBranch.install_command not in capsys.readouterr().err
