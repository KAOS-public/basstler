"""
Tests for restacking a stack and publishing it under leases, against bare repositories
standing in for the fork.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

import pytest

from basstler.directory_tree import DirectoryTree
from basstler.git.branch import Branch
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import (
    BisectAction,
    GitSubcommand,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.github.pull_request import PullRequestBase
from basstler.pull_request_stack.reader import PullRequestStackReader
from basstler.pull_request_stack.restack import (
    BranchRestackOutcome,
    RestackReport,
    StackRestack,
    UnmovedLocalCopy,
)
from basstler.text_file import TextFile

from basstler_testing.constants.environment import FileMode
from basstler_testing.constants.stack import RemoteName, StackBranch
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.git_hooks import (
    CheckoutHook,
    GitDirectory,
    ServerHook,
    work_in_another_worktree,
)
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.checkout_state import CheckoutState
from basstler_testing.started_by_git import GitStart, add_linked_worktree

from .listed_pull_requests import STACK_REPOSITORY, ListedPullRequests, stack_branch

# %% building and restacking a stack


SHARED_FILE = "a-shared-file"
"""
A file both the root and a branch of the stack change, so they conflict.
"""

REJECTING_HOOK = "#!/bin/sh\necho 'the fork refuses every push' >&2\nexit 1\n"
"""
A hook of the fork's making it refuse every push.
"""


@dataclass(kw_only=True)
class RestackRun:
    """
    One restack of a stack read from :class:`ListedPullRequests`, and what it wrote to
    GitHub.
    """

    report: RestackReport
    """
    What became of each branch.
    """

    client: RecordedGitHubClient
    """
    The client the stack was read and its pull requests retargeted through.
    """

    @property
    def outcomes(self) -> dict[str, BranchRestackOutcome]:
        """
        :return: Each branch's outcome, by branch.
        """
        return {
            branch.pull_request.head.name: branch.outcome
            for branch in self.report.branches
        }


def restack(
    fork_checkout: ForkCheckout, listed: ListedPullRequests, branch: str
) -> RestackRun:
    """
    :param fork_checkout: The checkout to restack from.
    :param listed: The fork's pull requests.
    :param branch: The branch the stack is named by.
    :return: The restack of that stack.
    """
    client = listed.client()
    stack = PullRequestStackReader(
        client=client, repository=STACK_REPOSITORY
    ).read_from_branch(branch=stack_branch(branch))
    report = StackRestack(
        stack=stack,
        remote=Remote(git=fork_checkout.git, location=RemoteName.ORIGIN),
        client=client,
    ).run()
    return RestackRun(report=report, client=client)


def a_chain(fork_checkout: ForkCheckout) -> ListedPullRequests:
    """
    Publish ``engine``, ``engine-ui`` on it and ``engine-docs`` on that, each with a
    pull request onto the one below.

    :param fork_checkout: The checkout to build them in.
    :return: Their pull requests.
    """
    listed = ListedPullRequests()
    below = StackBranch.BASE
    for branch in (StackBranch.ENGINE, StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS):
        fork_checkout.branch_from(
            name=branch, start_point=f"{RemoteName.ORIGIN}/{below}"
        )
        listed.open(head=branch, base=below)
        below = branch
    return listed


def holds(fork_checkout: ForkCheckout, ancestor: str, branch: str) -> bool:
    """
    :return: Whether the fork's *branch* holds the fork's *ancestor*.
    """
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    return fork_checkout.git.contains(
        candidate=UnresolvedRevision(expression=f"{RemoteName.ORIGIN}/{ancestor}"),
        descendant=UnresolvedRevision(expression=f"{RemoteName.ORIGIN}/{branch}"),
    )


def refuse_every_push(fork_checkout: ForkCheckout, *, hook: ServerHook) -> None:
    """
    :param fork_checkout: The checkout whose fork is to refuse every push.
    :param hook: The hook the fork refuses in.
    """
    refusing = fork_checkout.fork_path / GitDirectory.HOOKS / hook
    TextFile(path=refusing).write(text=REJECTING_HOOK)
    refusing.chmod(FileMode.EXECUTABLE)


def move_the_root(fork_checkout: ForkCheckout, *, checked_out: str) -> None:
    """
    Publish a commit on the root, so every branch of a stack on it has to move.

    :param fork_checkout: The checkout to commit in.
    :param checked_out: The branch it is on afterwards.
    """
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, checked_out)


def unmoved_copy(run: RestackRun, branch: str) -> UnmovedLocalCopy | None:
    """
    :param run: A restack.
    :param branch: A branch of its stack.
    :return: What it reports of the checkout's copy of that branch.
    """
    (copy,) = (
        restacked.unmoved_local_copy
        for restacked in run.report.branches
        if restacked.pull_request.head.name == branch
    )
    return copy


# %% carrying a move up the stack


def test_a_moved_branch_is_carried_into_every_branch_above_it(
    fork_checkout: ForkCheckout,
):
    """
    Every branch above a moved branch is rebased, the one below left as it is.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE, name="a-later-file", content="the engine moved\n"
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE_UI)

    assert (
        run.outcomes,
        holds(fork_checkout, StackBranch.ENGINE, StackBranch.ENGINE_UI),
        holds(fork_checkout, StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS),
    ) == (
        {
            StackBranch.ENGINE: BranchRestackOutcome.ALREADY_CURRENT,
            StackBranch.ENGINE_UI: BranchRestackOutcome.RESTACKED,
            StackBranch.ENGINE_DOCS: BranchRestackOutcome.RESTACKED,
        },
        True,
        True,
    )


def test_a_moved_root_is_carried_into_every_branch_of_a_tree(
    fork_checkout: ForkCheckout,
):
    """
    Both children of one parent are rebased onto its rebased commit.
    """
    listed = ListedPullRequests()
    fork_checkout.branch_from(
        name=StackBranch.ENGINE, start_point=f"{RemoteName.ORIGIN}/{StackBranch.BASE}"
    )
    listed.open(head=StackBranch.ENGINE, base=StackBranch.BASE)
    for branch in (StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS):
        fork_checkout.branch_from(
            name=branch, start_point=f"{RemoteName.ORIGIN}/{StackBranch.ENGINE}"
        )
        listed.open(head=branch, base=StackBranch.ENGINE)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (
        set(run.outcomes.values()),
        holds(fork_checkout, StackBranch.BASE, StackBranch.ENGINE_UI),
        holds(fork_checkout, StackBranch.ENGINE, StackBranch.ENGINE_UI),
        holds(fork_checkout, StackBranch.ENGINE, StackBranch.ENGINE_DOCS),
    ) == ({BranchRestackOutcome.RESTACKED}, True, True, True)


def test_a_branch_below_that_was_rebased_is_not_replayed_above_it(
    fork_checkout: ForkCheckout,
):
    """
    The root changed a line close to the one its two commits change, so git takes the
    rebased commits for others, and the first would conflict with the second.
    """
    fork_checkout.commit(name=SHARED_FILE, content="first\nsecond\nthird\n")
    fork_checkout.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, StackBranch.BASE
    )
    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    listed = ListedPullRequests()
    fork_checkout.branch_from(
        name=StackBranch.ENGINE, start_point=f"{RemoteName.ORIGIN}/{StackBranch.BASE}"
    )
    listed.open_chain(StackBranch.BASE, StackBranch.ENGINE, StackBranch.ENGINE_UI)
    for line in ("changed", "changed again"):
        fork_checkout.commit_on(
            branch=StackBranch.ENGINE,
            name=SHARED_FILE,
            content=f"{line}\nsecond\nthird\n",
        )
    fork_checkout.branch_from(
        name=StackBranch.ENGINE_UI,
        start_point=f"{RemoteName.ORIGIN}/{StackBranch.ENGINE}",
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE,
        name=SHARED_FILE,
        content="first\nsecond\nthe root moved\n",
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {BranchRestackOutcome.RESTACKED}


def test_a_commit_the_root_holds_already_is_not_kept_empty(fork_checkout: ForkCheckout):
    """
    A commit without a change would say something that did not happen.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE, name=SHARED_FILE, content="the same line\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name=SHARED_FILE, content="the same line\n"
    )

    restack(fork_checkout, listed, StackBranch.ENGINE)

    fork_checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
    subjects = fork_checkout.run_git(
        GitSubcommand.LOG,
        GitOption.SUBJECT_FORMAT,
        f"{RemoteName.ORIGIN}/{StackBranch.BASE}..{RemoteName.ORIGIN}/{StackBranch.ENGINE}",
    )
    assert subjects == f"write {fork_checkout.own_file(branch=StackBranch.ENGINE)}"


# %% conflicts


def test_a_branch_beside_one_that_conflicts_is_restacked(fork_checkout: ForkCheckout):
    """
    The rebase that stopped is not in the way of the next.
    """
    listed = ListedPullRequests()
    fork_checkout.branch_from(
        name=StackBranch.ENGINE, start_point=f"{RemoteName.ORIGIN}/{StackBranch.BASE}"
    )
    for branch in (StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS):
        fork_checkout.branch_from(
            name=branch, start_point=f"{RemoteName.ORIGIN}/{StackBranch.ENGINE}"
        )
    listed.open_chain(StackBranch.BASE, StackBranch.ENGINE, StackBranch.ENGINE_UI)
    listed.open_chain(StackBranch.ENGINE, StackBranch.ENGINE_DOCS)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE_UI, name=SHARED_FILE, content="the branch's line\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name=SHARED_FILE, content="the root's line\n"
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert run.outcomes == {
        StackBranch.ENGINE: BranchRestackOutcome.RESTACKED,
        StackBranch.ENGINE_UI: BranchRestackOutcome.CONFLICTS,
        StackBranch.ENGINE_DOCS: BranchRestackOutcome.RESTACKED,
    }


def test_a_rebase_the_project_refuses_is_no_conflict(fork_checkout: ForkCheckout):
    """
    There is no conflict to resolve, so git's own message is what helps.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.BASE)
    refusing = (
        fork_checkout.project_root
        / ".git"
        / GitDirectory.HOOKS
        / CheckoutHook.PRE_REBASE
    )
    TextFile(path=refusing).write(text=REJECTING_HOOK)
    refusing.chmod(FileMode.EXECUTABLE)

    with pytest.raises(GitCommandFailed):
        restack(fork_checkout, listed, StackBranch.ENGINE)


def test_a_conflict_is_reported_on_the_branch_whose_commit_conflicts(
    fork_checkout: ForkCheckout,
):
    """
    The conflict is not resolved: the branches at and above it stay as published.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE_UI, name=SHARED_FILE, content="the branch's line\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name=SHARED_FILE, content="the root's line\n"
    )
    published_above = {
        branch: fork_checkout.commit_on_the_fork(branch=branch)
        for branch in (StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS)
    }

    run = restack(fork_checkout, listed, StackBranch.ENGINE_DOCS)

    conflict = next(
        branch
        for branch in run.report.branches
        if branch.pull_request.head.name == StackBranch.ENGINE_UI
    )
    assert (
        run.outcomes,
        conflict.conflicting_paths,
        {
            branch: fork_checkout.commit_on_the_fork(branch=branch)
            for branch in published_above
        },
        holds(fork_checkout, StackBranch.BASE, StackBranch.ENGINE),
    ) == (
        {
            StackBranch.ENGINE: BranchRestackOutcome.RESTACKED,
            StackBranch.ENGINE_UI: BranchRestackOutcome.CONFLICTS,
            StackBranch.ENGINE_DOCS: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
        },
        (PurePosixPath(SHARED_FILE),),
        published_above,
        True,
    )


def test_a_branch_above_a_conflict_names_the_branch_that_conflicts(
    fork_checkout: ForkCheckout,
):
    """
    A blocked branch names the conflict it waits on, however far below.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE, name=SHARED_FILE, content="the branch's line\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name=SHARED_FILE, content="the root's line\n"
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert [branch.blocking_branch for branch in run.report.branches] == [
        None,
        stack_branch(StackBranch.ENGINE),
        stack_branch(StackBranch.ENGINE),
    ]


# %% bases that landed


def test_a_squash_merged_base_leaves_its_child_on_the_root_with_its_own_work_alone(
    fork_checkout: ForkCheckout,
):
    """
    Only the child's own commits are replayed, and its pull request is retargeted.
    """
    listed = ListedPullRequests()
    fork_checkout.branch_from(
        name=StackBranch.ENGINE, start_point=f"{RemoteName.ORIGIN}/{StackBranch.BASE}"
    )
    engine_tip = fork_checkout.commit_on(
        branch=StackBranch.ENGINE,
        name=fork_checkout.own_file(branch=StackBranch.ENGINE),
        content="revised\n",
    )
    fork_checkout.branch_from(
        name=StackBranch.ENGINE_UI,
        start_point=f"{RemoteName.ORIGIN}/{StackBranch.ENGINE}",
    )
    landed = listed.merged(
        head=StackBranch.ENGINE, base=StackBranch.BASE, head_commit=engine_tip
    )
    child = listed.open(head=StackBranch.ENGINE_UI, base=StackBranch.ENGINE)
    fork_checkout.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        f"{engine_tip}:{ReferenceNamespace.PULL_REQUESTS}/{landed.number}/head",
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE,
        name=fork_checkout.own_file(branch=StackBranch.ENGINE),
        content="revised\n",
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE_UI)

    assert (
        run.outcomes,
        fork_checkout.run_git(
            GitSubcommand.DIFF,
            GitOption.NAME_ONLY,
            f"{RemoteName.ORIGIN}/{StackBranch.BASE}",
            f"{RemoteName.ORIGIN}/{StackBranch.ENGINE_UI}",
        ),
        run.client.writes,
    ) == (
        {StackBranch.ENGINE_UI: BranchRestackOutcome.RESTACKED},
        fork_checkout.own_file(branch=StackBranch.ENGINE_UI),
        [
            PullRequestBase(
                repository=STACK_REPOSITORY,
                number=child.number,
                base=Branch(repository=STACK_REPOSITORY, name=StackBranch.BASE),
            )
        ],
    )


# %% what is never overwritten


def test_unpublished_local_commits_hold_their_branch_and_those_above_it_back(
    fork_checkout: ForkCheckout,
):
    """
    A local copy ahead of the fork is never overwritten.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.ENGINE)
    unpublished = fork_checkout.commit(
        name="an-unpublished-file", content="not on the fork\n"
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    published = {
        branch: fork_checkout.commit_on_the_fork(branch=branch)
        for branch in (StackBranch.ENGINE, StackBranch.ENGINE_UI)
    }

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (
        run.outcomes,
        {
            branch: fork_checkout.commit_on_the_fork(branch=branch)
            for branch in published
        },
        fork_checkout.git.local_commit(branch=StackBranch.ENGINE),
    ) == (
        {
            StackBranch.ENGINE: BranchRestackOutcome.LOCAL_COMMITS_UNPUBLISHED,
            StackBranch.ENGINE_UI: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
            StackBranch.ENGINE_DOCS: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
        },
        published,
        unpublished,
    )


@pytest.mark.parametrize(
    ("checked_out", "outcomes"),
    [
        (
            StackBranch.ENGINE,
            (
                BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
                BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
                BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
            ),
        ),
        (
            StackBranch.ENGINE_UI,
            (
                BranchRestackOutcome.RESTACKED,
                BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
                BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
            ),
        ),
        (
            StackBranch.ENGINE_DOCS,
            (
                BranchRestackOutcome.RESTACKED,
                BranchRestackOutcome.RESTACKED,
                BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
            ),
        ),
    ],
)
def test_a_branch_another_worktree_has_checked_out_holds_those_above_it_back(
    fork_checkout: ForkCheckout,
    tmp_path: Path,
    checked_out: StackBranch,
    outcomes: tuple[BranchRestackOutcome, ...],
):
    """
    Git moves no branch that another worktree has checked out, so rebasing the branches
    above it would put them on a copy of its commits that no branch holds.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    elsewhere = tmp_path / "elsewhere"
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        elsewhere.as_posix(),
        checked_out,
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    published = {
        branch: fork_checkout.commit_on_the_fork(branch=branch)
        for branch in (
            StackBranch.ENGINE,
            StackBranch.ENGINE_UI,
            StackBranch.ENGINE_DOCS,
        )
    }

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    (held,) = (
        branch
        for branch in run.report.branches
        if branch.outcome is BranchRestackOutcome.CHECKED_OUT_ELSEWHERE
    )
    assert run.outcomes == dict(zip(published, outcomes, strict=True))
    assert elsewhere.as_posix() in held.refusal
    assert {
        branch
        for branch, commit in published.items()
        if fork_checkout.commit_on_the_fork(branch=branch) != commit
    } == {
        branch
        for branch, outcome in run.outcomes.items()
        if outcome is BranchRestackOutcome.RESTACKED
    }


def test_the_checkouts_branch_stays_where_another_worktree_has_it_checked_out_too(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Moved from here, the branch would leave the other worktree's files behind, and git
    there would list them as changes.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.ENGINE)
    elsewhere = tmp_path / "elsewhere"
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.FORCE,
        elsewhere.as_posix(),
        StackBranch.ENGINE,
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    other = GitCommandRunner(working_directory=elsewhere)
    assert (
        run.outcomes[StackBranch.ENGINE],
        other.run(GitSubcommand.STATUS, GitOption.PORCELAIN),
    ) == (BranchRestackOutcome.CHECKED_OUT_ELSEWHERE, "")


@pytest.mark.parametrize(
    "stopped",
    [
        pytest.param(
            (
                GitSubcommand.REBASE,
                GitOption.EXECUTE,
                "false",
                f"{SymbolicReference.HEAD}~1",
            ),
            id="rebase",
        ),
        pytest.param(
            (
                GitSubcommand.BISECT,
                BisectAction.START,
                SymbolicReference.HEAD,
                f"{SymbolicReference.HEAD}~2",
            ),
            id="bisect",
        ),
    ],
)
def test_a_branch_another_worktree_stopped_in_the_middle_of_holds_those_above_it_back(
    fork_checkout: ForkCheckout, tmp_path: Path, stopped: tuple[str, ...]
):
    """
    Git detaches the worktree meanwhile, and still moves its branch for no other.
    """
    listed = a_chain(fork_checkout)
    for branch in (StackBranch.ENGINE, StackBranch.BASE):
        fork_checkout.commit_on(
            branch=branch, name=f"a-later-{branch}-file", content="moved\n"
        )
    other = GitCommandRunner(working_directory=tmp_path / "engine")
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        other.working_directory.as_posix(),
        StackBranch.ENGINE,
    )
    other.attempt(*stopped)
    published = {
        branch: fork_checkout.commit_on_the_fork(branch=branch)
        for branch in (StackBranch.ENGINE, StackBranch.ENGINE_UI)
    }

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert other.checked_out_branch() == ""
    assert run.outcomes == {
        StackBranch.ENGINE: BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
        StackBranch.ENGINE_UI: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
        StackBranch.ENGINE_DOCS: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
    }
    assert {
        branch: fork_checkout.commit_on_the_fork(branch=branch) for branch in published
    } == published


@pytest.mark.parametrize("locked", [False, True])
def test_a_branch_of_a_worktree_out_of_reach_stays_where_it_is(
    fork_checkout: ForkCheckout, tmp_path: Path, locked: bool
):
    """
    Once the disk it is on is back, its files are what the branch holds.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    elsewhere = tmp_path / "engine"
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        elsewhere.as_posix(),
        StackBranch.ENGINE,
    )
    if locked:
        fork_checkout.run_git(
            GitSubcommand.WORKTREE, WorktreeAction.LOCK, elsewhere.as_posix()
        )
    out_of_reach = elsewhere.rename(tmp_path / "out-of-reach")
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    other = GitCommandRunner(working_directory=out_of_reach.rename(elsewhere))
    assert (
        run.outcomes[StackBranch.ENGINE],
        other.run(GitSubcommand.STATUS, GitOption.PORCELAIN),
    ) == (BranchRestackOutcome.CHECKED_OUT_ELSEWHERE, "")


def test_a_branch_of_a_worktree_that_is_gone_is_restacked_once_git_forgets_it(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Nothing else tells that worktree from one on a disk that comes back.
    """
    listed = a_chain(fork_checkout)
    worktree = tmp_path / "engine"
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        worktree.as_posix(),
        StackBranch.ENGINE,
    )
    DirectoryTree(root=worktree).remove()
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )

    held = restack(fork_checkout, listed, StackBranch.ENGINE)
    fork_checkout.run_git(
        *(
            GitSubcommand.WORKTREE,
            WorktreeAction.REMOVE,
            GitOption.FORCE,
            GitOption.FORCE,
        ),
        worktree.as_posix(),
    )
    freed = restack(fork_checkout, listed, StackBranch.ENGINE)

    path = worktree.resolve().as_posix()
    assert [
        branch.refusal
        for branch in held.report.branches
        if branch.outcome is BranchRestackOutcome.CHECKED_OUT_ELSEWHERE
    ] == [
        f"'{StackBranch.ENGINE}' is checked out, rebased or bisected in '{path}'; only if '{path}' is gone for "
        f"good, free the branch with `git worktree remove --force --force {path}`"
    ]
    assert freed.outcomes[StackBranch.ENGINE] is BranchRestackOutcome.RESTACKED


def test_the_checkouts_branch_stays_while_another_worktree_rebases_it(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    That rebase, once done, would put the branch back on what it was started from.
    """
    listed = a_chain(fork_checkout)
    for branch in (StackBranch.ENGINE, StackBranch.BASE):
        fork_checkout.commit_on(
            branch=branch, name=f"a-later-{branch}-file", content="moved\n"
        )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    other = GitCommandRunner(working_directory=tmp_path / "engine")
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        other.working_directory.as_posix(),
        StackBranch.ENGINE,
    )
    other.attempt(
        GitSubcommand.REBASE, GitOption.EXECUTE, "false", f"{SymbolicReference.HEAD}~1"
    )
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.IGNORE_OTHER_WORKTREES,
        StackBranch.ENGINE,
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert run.outcomes[StackBranch.ENGINE] is (
        BranchRestackOutcome.CHECKED_OUT_ELSEWHERE
    )


@pytest.mark.parametrize(
    "checked_out", [StackBranch.ENGINE, StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS]
)
def test_a_current_stack_needs_no_attention_wherever_it_is_checked_out(
    fork_checkout: ForkCheckout, tmp_path: Path, checked_out: StackBranch
):
    """
    A branch that already holds what it builds on is not to be moved.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        (tmp_path / "elsewhere").as_posix(),
        checked_out,
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (set(run.outcomes.values()), run.report.needs_attention) == (
        {BranchRestackOutcome.ALREADY_CURRENT},
        False,
    )


@pytest.mark.parametrize("moved", [StackBranch.ENGINE, StackBranch.ENGINE_UI])
def test_a_current_branch_checked_out_elsewhere_does_not_hold_those_above_it_back(
    fork_checkout: ForkCheckout, tmp_path: Path, moved: StackBranch
):
    """
    Those above it are carried onto where it is published, also when the other
    worktree's copy is behind that.
    """
    listed = a_chain(fork_checkout)
    before = fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression=StackBranch.ENGINE)
    )
    fork_checkout.commit_on(branch=moved, name="a-later-file", content="moved\n")
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    fork_checkout.run_git(
        GitSubcommand.BRANCH, GitOption.FORCE, StackBranch.ENGINE, str(before)
    )
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        (tmp_path / "engine").as_posix(),
        StackBranch.ENGINE,
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (
        run.outcomes[StackBranch.ENGINE],
        run.outcomes[StackBranch.ENGINE_DOCS],
        run.report.needs_attention,
        holds(fork_checkout, StackBranch.ENGINE, StackBranch.ENGINE_UI),
        holds(fork_checkout, StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS),
        fork_checkout.git.commit_at(
            revision=UnresolvedRevision(expression=StackBranch.ENGINE)
        ),
    ) == (
        BranchRestackOutcome.ALREADY_CURRENT,
        BranchRestackOutcome.RESTACKED,
        False,
        True,
        True,
        before,
    )


# %% what somebody does meanwhile


@pytest.mark.parametrize(
    ("checked_out", "during"),
    [
        pytest.param(StackBranch.ENGINE, CheckoutHook.PRE_REBASE, id="bottom, rebase"),
        pytest.param(StackBranch.ENGINE_DOCS, ServerHook.PRE_RECEIVE, id="top, push"),
        pytest.param(
            "outside", CheckoutHook.PRE_REBASE, id="outside the stack, rebase"
        ),
    ],
)
def test_a_commit_made_in_another_worktree_meanwhile_stays_on_its_branch(
    fork_checkout: ForkCheckout,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    checked_out: str,
    during: ServerHook | CheckoutHook,
):
    """
    The restack moves no branch another worktree has checked out.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.BRANCH, "outside", StackBranch.ENGINE)
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    other = GitCommandRunner(working_directory=tmp_path / "other")
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        other.working_directory.as_posix(),
        checked_out,
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    before = other.commit_at(revision=UnresolvedRevision.head)
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=during,
        worktree=other.working_directory,
        command=f"{GitSubcommand.COMMIT} {GitOption.QUIET} {GitOption.ALLOW_EMPTY} {GitOption.MESSAGE} meanwhile",
    )

    restack(fork_checkout, listed, StackBranch.ENGINE)

    assert other.checked_out_branch() == checked_out
    assert other.commit_at(revision=UnresolvedRevision.head) != before
    assert (
        other.commit_at(
            revision=UnresolvedRevision(expression=f"{SymbolicReference.HEAD}~1")
        )
        == before
    )


def test_a_branch_made_meanwhile_stays_where_it_was_made(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    It is not the stack's, so the restack does not move it.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    root = fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression=StackBranch.BASE)
    )
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=CheckoutHook.PRE_REBASE,
        worktree=fork_checkout.project_root,
        command=f"branch meanwhile {StackBranch.BASE}",
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {BranchRestackOutcome.RESTACKED}
    assert (
        fork_checkout.git.commit_at(revision=UnresolvedRevision(expression="meanwhile"))
        == root
    )


def test_a_branch_moved_while_its_commits_are_rebased_stops_no_restack(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    It is not the stack's, so where it is matters to nobody but its owner.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.BRANCH, "outside", StackBranch.ENGINE)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=CheckoutHook.POST_COMMIT,
        worktree=fork_checkout.project_root,
        command=f"branch --force outside {StackBranch.BASE}",
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {BranchRestackOutcome.RESTACKED}
    assert fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression="outside")
    ) == (
        fork_checkout.git.commit_at(
            revision=UnresolvedRevision(expression=StackBranch.BASE)
        )
    )


def test_a_branch_reset_in_its_worktree_meanwhile_stays_there(
    fork_checkout: ForkCheckout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Moved under that worktree, it would leave changes there nobody made.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(GitSubcommand.BRANCH, "outside", StackBranch.ENGINE_UI)
    other = GitCommandRunner(working_directory=tmp_path / "other")
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        other.working_directory.as_posix(),
        "outside",
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=CheckoutHook.PRE_REBASE,
        worktree=other.working_directory,
        command=f"reset --quiet --hard {StackBranch.BASE}",
    )

    restack(fork_checkout, listed, StackBranch.ENGINE)

    assert other.commit_at(revision=UnresolvedRevision.head) == (
        fork_checkout.git.commit_at(
            revision=UnresolvedRevision(expression=StackBranch.BASE)
        )
    )
    assert other.run(GitSubcommand.STATUS, GitOption.PORCELAIN) == ""


@pytest.mark.parametrize("push_is_refused", [True, False])
def test_a_branch_checked_out_elsewhere_during_the_push_stays_there(
    fork_checkout: ForkCheckout,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    push_is_refused: bool,
):
    """
    Moved under that worktree, it would leave changes there nobody made.
    """
    listed = a_chain(fork_checkout)
    before = fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression=StackBranch.ENGINE)
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    other = GitCommandRunner(working_directory=tmp_path / "other")
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.DETACH,
        other.working_directory.as_posix(),
        StackBranch.BASE,
    )
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=ServerHook.PRE_RECEIVE,
        worktree=other.working_directory,
        command=f"checkout --quiet {StackBranch.ENGINE}",
    )
    if push_is_refused:
        refuse_every_push(fork_checkout, hook=ServerHook.UPDATE)

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {
        BranchRestackOutcome.PUSH_REFUSED
        if push_is_refused
        else BranchRestackOutcome.RESTACKED
    }
    assert other.commit_at(revision=UnresolvedRevision.head) == before
    assert other.run(GitSubcommand.STATUS, GitOption.PORCELAIN) == ""


@pytest.mark.parametrize(
    ("during", "push_is_refused"),
    [
        pytest.param(CheckoutHook.POST_COMMIT, False, id="rebase"),
        pytest.param(ServerHook.PRE_RECEIVE, False, id="push"),
        pytest.param(ServerHook.PRE_RECEIVE, True, id="refused push"),
    ],
)
def test_a_branch_of_the_stack_moved_meanwhile_stays_where_it_was_put(
    fork_checkout: ForkCheckout,
    monkeypatch: pytest.MonkeyPatch,
    during: ServerHook | CheckoutHook,
    push_is_refused: bool,
):
    """
    What somebody put there may be nowhere else.
    """
    listed = a_chain(fork_checkout)
    theirs = fork_checkout.commit(name="their-file", content="theirs\n")
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    fork_checkout.run_git(
        GitSubcommand.BRANCH,
        GitOption.FORCE,
        StackBranch.ENGINE_DOCS,
        f"{RemoteName.ORIGIN}/{StackBranch.ENGINE_DOCS}",
    )
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=during,
        worktree=fork_checkout.project_root,
        command=f"branch --force {StackBranch.ENGINE} {theirs}",
    )
    if push_is_refused:
        refuse_every_push(fork_checkout, hook=ServerHook.UPDATE)

    restack(fork_checkout, listed, StackBranch.ENGINE)

    assert fork_checkout.git.local_commit(branch=StackBranch.ENGINE) == theirs


def test_a_branch_outside_the_stack_stays_where_it_is_where_git_is_set_to_move_it(
    fork_checkout: ForkCheckout,
):
    """
    With ``rebase.updateRefs`` git moves every branch on the commits it rebases.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.REBASE_MOVES_BRANCHES, "true"
    )
    fork_checkout.run_git(GitSubcommand.BRANCH, "outside", StackBranch.ENGINE)
    before = fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression="outside")
    )
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )

    restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (
        fork_checkout.git.commit_at(revision=UnresolvedRevision(expression="outside"))
        == before
    )


@pytest.mark.parametrize("during", [CheckoutHook.PRE_REBASE, ServerHook.PRE_RECEIVE])
def test_a_commit_made_in_the_invoking_checkout_meanwhile_stays_on_its_branch(
    fork_checkout: ForkCheckout,
    monkeypatch: pytest.MonkeyPatch,
    during: ServerHook | CheckoutHook,
):
    """
    The reported command puts it on the restacked branch.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.ENGINE)
    before = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=during,
        worktree=fork_checkout.project_root,
        command=f"{GitSubcommand.COMMIT} {GitOption.QUIET} {GitOption.ALLOW_EMPTY} {GitOption.MESSAGE} meanwhile",
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    git = fork_checkout.git
    assert git.checked_out_branch() == StackBranch.ENGINE
    assert (
        git.commit_at(
            revision=UnresolvedRevision(expression=f"{SymbolicReference.HEAD}~1")
        )
        == before
    )
    copy = unmoved_copy(run, StackBranch.ENGINE)
    fork_checkout.run_git(*copy.moving_command)
    assert (
        git.run(GitSubcommand.LOG, GitOption.ONE_COMMIT, GitOption.SUBJECT_FORMAT)
        == "meanwhile"
    )
    assert git.commit_at(
        revision=UnresolvedRevision(expression=f"{SymbolicReference.HEAD}~1")
    ) == (fork_checkout.commit_on_the_fork(branch=StackBranch.ENGINE))


def test_a_commit_published_meanwhile_stays_published(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    One branch that moved on the fork holds the whole push back, so the fork never has
    half a restack.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.BASE)
    theirs = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)
    published = {
        branch: fork_checkout.commit_on_the_fork(branch=branch)
        for branch in (StackBranch.ENGINE, StackBranch.ENGINE_UI)
    }
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=CheckoutHook.PRE_REBASE,
        worktree=fork_checkout.project_root,
        command=(
            f"{RemoteSubcommand.PUSH} {GitOption.QUIET} {GitOption.FORCE} {RemoteName.ORIGIN} "
            f"{theirs}:{ReferenceNamespace.BRANCHES}/{StackBranch.ENGINE_DOCS}"
        ),
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {BranchRestackOutcome.PUSH_REFUSED}
    assert fork_checkout.commit_on_the_fork(branch=StackBranch.ENGINE_DOCS) == theirs
    assert {
        branch: fork_checkout.commit_on_the_fork(branch=branch) for branch in published
    } == published


# %% a copy git cannot move


@pytest.mark.parametrize(
    ("name", "ignored"),
    [
        pytest.param("a-file", False, id="changed"),
        pytest.param("a-new-file", False, id="untracked"),
        pytest.param("a-new-file", True, id="ignored"),
    ],
)
def test_a_file_of_the_checkout_in_the_way_of_the_restacked_branch_is_kept(
    fork_checkout: ForkCheckout, name: str, ignored: bool
):
    """
    Its branch is published all the same, and the report says what to do.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name=name, content="the root's line\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.ENGINE)
    before = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)
    if ignored:
        TextFile(path=fork_checkout.project_root / ".git" / "info" / "exclude").write(
            text=f"{name}\n"
        )
    written = TextFile(path=fork_checkout.project_root / name)
    written.write(text="only here\n")

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {BranchRestackOutcome.RESTACKED}
    assert written.read() == "only here\n"
    assert fork_checkout.git.checked_out_branch() == StackBranch.ENGINE
    assert fork_checkout.git.commit_at(revision=UnresolvedRevision.head) == before
    assert name in unmoved_copy(run, StackBranch.ENGINE).reason
    assert unmoved_copy(run, StackBranch.ENGINE_UI) is None


def test_a_branch_whose_reference_is_locked_holds_those_above_it_back(
    fork_checkout: ForkCheckout,
):
    """
    Another git process may be moving it, and no worktree has it checked out.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.BASE)
    lock = (
        fork_checkout.project_root
        / ".git"
        / f"{ReferenceNamespace.BRANCHES}/{StackBranch.ENGINE}.lock"
    )
    lock.touch()

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert run.outcomes == {
        StackBranch.ENGINE: BranchRestackOutcome.LOCAL_COPY_NOT_WRITABLE,
        StackBranch.ENGINE_UI: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
        StackBranch.ENGINE_DOCS: BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
    }


def test_a_copy_locked_once_its_branch_is_published_is_reported(
    fork_checkout: ForkCheckout, monkeypatch: pytest.MonkeyPatch
):
    """
    Git writing a configuration file there stands in for the process holding the lock.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.BASE)
    before = fork_checkout.git.commit_at(
        revision=UnresolvedRevision(expression=StackBranch.ENGINE)
    )
    lock = f".git/{ReferenceNamespace.BRANCHES}/{StackBranch.ENGINE}.lock"
    work_in_another_worktree(
        monkeypatch,
        fork_checkout,
        during=ServerHook.PRE_RECEIVE,
        worktree=fork_checkout.project_root,
        command=f"config --file {lock} held.by another-process",
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert run.outcomes[StackBranch.ENGINE] is BranchRestackOutcome.RESTACKED
    assert (
        fork_checkout.git.commit_at(
            revision=UnresolvedRevision(expression=StackBranch.ENGINE)
        )
        == before
    )
    assert lock in unmoved_copy(run, StackBranch.ENGINE).reason


def test_the_upstream_of_a_branch_is_set_as_it_was(fork_checkout: ForkCheckout):
    """
    With these settings, git takes a branch moved to where it is for a new one.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.BASE)
    fork_checkout.run_git(
        GitSubcommand.BRANCH,
        GitOption.QUIET,
        f"--set-upstream-to={RemoteName.ORIGIN}/{StackBranch.ENGINE}",
        StackBranch.ENGINE,
    )
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.BRANCH_TRACKING, "inherit"
    )
    fork_checkout.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.BRANCH_REBASE_ON_PULL, "always"
    )
    settings = (GitSubcommand.CONFIGURATION, GitOption.GET_MATCHING, "^branch\\.")
    before = fork_checkout.run_git(*settings)

    restack(fork_checkout, listed, StackBranch.ENGINE)

    assert fork_checkout.run_git(*settings) == before


# %% a push that is refused


def test_a_refused_push_publishes_nothing_and_leaves_the_local_branches_alone(
    fork_checkout: ForkCheckout,
):
    """
    The push is atomic, so the fork never holds half a restack.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE, name="a-later-file", content="the engine moved\n"
    )
    local = {
        branch: fork_checkout.git.local_commit(branch=branch)
        for branch in (StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS)
    }
    refuse_every_push(fork_checkout, hook=ServerHook.PRE_RECEIVE)

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (
        run.outcomes,
        {branch: fork_checkout.commit_on_the_fork(branch=branch) for branch in local},
        {branch: fork_checkout.git.local_commit(branch=branch) for branch in local},
    ) == (
        {
            StackBranch.ENGINE: BranchRestackOutcome.ALREADY_CURRENT,
            StackBranch.ENGINE_UI: BranchRestackOutcome.PUSH_REFUSED,
            StackBranch.ENGINE_DOCS: BranchRestackOutcome.PUSH_REFUSED,
        },
        local,
        local,
    )


# %% the invoking checkout


def test_the_invoking_checkout_stays_on_its_branch_at_the_restacked_commit(
    fork_checkout: ForkCheckout,
):
    """
    The caller picks up the restack of their own branch.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE, name="a-later-file", content="the engine moved\n"
    )
    fork_checkout.run_git(
        GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.ENGINE_UI
    )

    restack(fork_checkout, listed, StackBranch.ENGINE_UI)

    assert (
        fork_checkout.git.checked_out_branch(),
        fork_checkout.git.commit_at(revision=UnresolvedRevision.head),
    ) == (
        StackBranch.ENGINE_UI,
        fork_checkout.commit_on_the_fork(branch=StackBranch.ENGINE_UI),
    )


def test_the_files_of_the_invoking_checkout_are_those_of_the_restacked_commit(
    fork_checkout: ForkCheckout,
):
    """
    A change not committed yet stays in them.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.ENGINE)
    before = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)
    own_file = fork_checkout.own_file(branch=StackBranch.ENGINE)
    edited = TextFile(path=fork_checkout.project_root / own_file)
    edited.write(text="not committed yet\n")

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    after = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)
    assert after != before
    assert after == fork_checkout.commit_on_the_fork(branch=StackBranch.ENGINE)
    assert (
        fork_checkout.run_git(
            GitSubcommand.DIFF, GitOption.NAME_ONLY, SymbolicReference.HEAD
        )
        == own_file
    )
    assert edited.read() == "not committed yet\n"
    assert unmoved_copy(run, StackBranch.ENGINE) is None


def test_a_checkout_without_copies_of_the_branches_gets_them(
    fork_checkout: ForkCheckout,
):
    """
    A fresh clone has only the default branch.
    """
    listed = a_chain(fork_checkout)
    move_the_root(fork_checkout, checked_out=StackBranch.BASE)
    branches = (StackBranch.ENGINE, StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS)
    fork_checkout.run_git(
        GitSubcommand.BRANCH,
        GitOption.QUIET,
        GitOption.DELETE,
        GitOption.FORCE,
        *branches,
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert set(run.outcomes.values()) == {BranchRestackOutcome.RESTACKED}
    assert {
        branch: fork_checkout.git.local_commit(branch=branch) for branch in branches
    } == {
        branch: fork_checkout.commit_on_the_fork(branch=branch) for branch in branches
    }


# %% a git older than some of its options


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_stack_is_restacked_with_an_old_git(fork_checkout: ForkCheckout):
    """
    Git before 2.38 never moves a branch along with a rebase, and knows no option
    against it.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert run.outcomes == dict.fromkeys(
        (StackBranch.ENGINE, StackBranch.ENGINE_UI, StackBranch.ENGINE_DOCS),
        BranchRestackOutcome.RESTACKED,
    )


@NEEDS_SCRIPT_AS_EXECUTABLE
@pytest.mark.usefixtures("old_git")
def test_a_branch_checked_out_elsewhere_stays_there_with_an_old_git(
    fork_checkout: ForkCheckout, tmp_path: Path
):
    """
    Git before 2.38 would move it, and that worktree list changes nobody made.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.BASE, name="a-later-file", content="the root moved\n"
    )
    fork_checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH)
    other = GitCommandRunner(working_directory=tmp_path / "engine")
    fork_checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        other.working_directory.as_posix(),
        StackBranch.ENGINE,
    )

    run = restack(fork_checkout, listed, StackBranch.ENGINE)

    assert (
        run.outcomes[StackBranch.ENGINE],
        other.run(GitSubcommand.STATUS, GitOption.PORCELAIN),
    ) == (BranchRestackOutcome.CHECKED_OUT_ELSEWHERE, "")


# %% started by git itself


@pytest.mark.parametrize("start", GitStart)
def test_a_restack_leaves_the_worktree_git_started_it_in(
    fork_checkout: ForkCheckout, start: GitStart
):
    """
    The branches are switched in a temporary worktree, which works in its own repository.
    """
    listed = a_chain(fork_checkout)
    fork_checkout.commit_on(
        branch=StackBranch.ENGINE,
        name=fork_checkout.own_file(branch=StackBranch.ENGINE),
        content="the engine moved\n",
    )
    worktree = add_linked_worktree(checkout=fork_checkout.project_root, branch="linked")
    before = CheckoutState.read(checkout=worktree)

    with start.start_this_process(checkout=worktree):
        run = restack(
            replace(fork_checkout, project_root=worktree),
            listed,
            StackBranch.ENGINE_DOCS,
        )

    assert run.outcomes == {
        StackBranch.ENGINE: BranchRestackOutcome.ALREADY_CURRENT,
        StackBranch.ENGINE_UI: BranchRestackOutcome.RESTACKED,
        StackBranch.ENGINE_DOCS: BranchRestackOutcome.RESTACKED,
    }
    assert CheckoutState.read(checkout=worktree) == before
