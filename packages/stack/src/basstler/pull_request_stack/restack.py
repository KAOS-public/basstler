"""
Restacking a stack: rebasing each branch onto what it builds on, publishing every moved
branch under a lease, and retargeting each pull request whose base landed.
"""

from __future__ import annotations

import shlex
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.git.branch import Branch
from basstler.git.commands import CommitLease, GitCommandFailed, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git.worktree import ScratchWorktree
from basstler.github.client import GitHubWriter
from basstler.github.pull_request import PullRequestBase
from basstler.github.repository import PullRequestReference, Repository
from basstler.pull_request_stack.model import PullRequestStack, StackedPullRequest
from basstler.git.command_options import GitOption

# %% what became of each branch


class BranchRestackOutcome(StrEnum):
    """
    What a restack did with one branch of the stack.
    """

    RESTACKED = "restacked"
    """
    Rebased onto what it builds on and published.
    """

    ALREADY_CURRENT = "already-current"
    """
    Already held what it builds on, so nothing changed.
    """

    CONFLICTS = "conflicts"
    """
    A commit of its own conflicts with what it builds on; it is left as published.
    """

    BLOCKED_BY_BRANCH_BELOW = "blocked-by-branch-below"
    """
    A branch it builds on was not restacked, so it is left as published.
    """

    LOCAL_COMMITS_UNPUBLISHED = "local-commits-unpublished"
    """
    The checkout's copy holds commits the published branch lacks, so it is left alone.
    """

    CHECKED_OUT_ELSEWHERE = "checked-out-elsewhere"
    """
    It has to move, but git does not move a branch another worktree has checked out, or
    is rebasing or bisecting; it is left as published.
    """

    LOCAL_COPY_NOT_WRITABLE = "local-copy-not-writable"
    """
    It has to move, but git cannot write the checkout's copy, which another git process
    may be writing; it is left as published.
    """

    PUSH_REFUSED = "push-refused"
    """
    Rebased, but the remote refused the push publishing the stack, so nothing is.
    """


class RestackResult(ABC):
    """
    What a restack left behind, for one branch or for a whole stack.
    """

    @property
    @abstractmethod
    def needs_attention(self) -> bool:
        """
        Whether a branch was left behind what it builds on.
        """


@dataclass(frozen=True, kw_only=True)
class RefusalToMove:
    """
    Why the checkout's copy of a branch cannot be moved.
    """

    outcome: BranchRestackOutcome
    """
    What becomes of the branch when it is not published yet.
    """

    message: str
    """
    What git said refusing.
    """


@dataclass(frozen=True, kw_only=True)
class UnmovedLocalCopy:
    """
    The checkout's copy of a published branch, left where it was.
    """

    reason: str
    """
    What git said refusing to move it.
    """

    moving_command: tuple[str, ...]
    """
    The arguments of the git command putting the copy, with any commit made on it since,
    on the published branch, to be run once what the reason names is out of the way.
    """

    @property
    def explanation(self) -> str:
        """
        :return: Why the copy was left, and the command that moves it.
        """
        command = shlex.join(["git", *self.moving_command])
        return f"{self.reason}; to put it on what was published, run: {command}"


@dataclass(frozen=True, kw_only=True)
class BranchRestack(RestackResult):
    """
    What a restack did with the branch of one pull request, and why.
    """

    pull_request: StackedPullRequest
    """
    The pull request whose head branch was restacked.
    """

    outcome: BranchRestackOutcome
    """
    What became of its branch.
    """

    conflicting_paths: tuple[PurePosixPath, ...] = ()
    """
    The files its conflicting commit left unmerged, for
    :attr:`BranchRestackOutcome.CONFLICTS`.
    """

    blocking_branch: Branch[Repository] | None = None
    """
    The branch below it that was not restacked, for
    :attr:`BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW`.
    """

    retargeted_base: Branch[Repository] | None = None
    """
    The branch its pull request was retargeted onto because its base landed.
    """

    refusal: str = ""
    """
    What the remote said refusing the push, for
    :attr:`BranchRestackOutcome.PUSH_REFUSED`, or git refusing to move the checkout's
    copy, for :attr:`BranchRestackOutcome.CHECKED_OUT_ELSEWHERE` and
    :attr:`BranchRestackOutcome.LOCAL_COPY_NOT_WRITABLE`.
    """

    unmoved_local_copy: UnmovedLocalCopy | None = None
    """
    The checkout's copy, where it did not follow its branch once that was published.
    """

    @property
    def needs_attention(self) -> bool:
        return self.outcome not in (
            BranchRestackOutcome.RESTACKED,
            BranchRestackOutcome.ALREADY_CURRENT,
        )


@dataclass(frozen=True, kw_only=True)
class RestackReport(RestackResult):
    """
    What a restack did with every branch of one stack.
    """

    root: Branch[Repository]
    """
    The branch the stack builds on.
    """

    branches: tuple[BranchRestack, ...]
    """
    Each branch's outcome, each after the branch it builds on.
    """

    @property
    def needs_attention(self) -> bool:
        return any(branch.needs_attention for branch in self.branches)


# %% one branch's rebase


@dataclass(frozen=True, kw_only=True)
class BranchRebase:
    """
    The commits a branch's rebase starts from and what it replays them onto.
    """

    onto: GitCommit
    """
    The commit the branch is rebased onto.
    """

    work_start: GitCommit
    """
    The commit the branch's own work follows.
    """

    tip: GitCommit
    """
    The commit the branch is published at.
    """


@dataclass(frozen=True, kw_only=True)
class RebaseConflict:
    """
    What stopped a rebase.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files the commit being replayed left unmerged.
    """


# %% the restack


@dataclass(kw_only=True)
class StackRestack:
    """
    Restacks one stack from the checkout :attr:`remote` is reached from, which stays on
    its branch, and publishes only what moved.

    The checkout's copy of a published branch follows it where no commit or file is
    lost.
    """

    stack: PullRequestStack
    """
    The stack to restack.
    """

    remote: Remote
    """
    The remote holding the stack's branches, which they are fetched from and pushed to;
    its checkout keeps every change not committed.
    """

    client: GitHubWriter
    """
    The client retargeting pull requests whose base landed.
    """

    published: dict[Branch[Repository], GitCommit] = field(default_factory=dict)
    """
    The commit each branch of the stack is published at, as fetched.
    """

    local_before: dict[Branch[Repository], GitCommit | None] = field(
        default_factory=dict
    )
    """
    The commit the checkout's copy of each branch was at, ``None`` where it had none.
    """

    outcomes: dict[Branch[Repository], BranchRestack] = field(default_factory=dict)
    """
    The outcome of each branch concluded so far.
    """

    rebased_tips: dict[Branch[Repository], GitCommit] = field(default_factory=dict)
    """
    The commit each branch rebased without conflict is at now.
    """

    def run(self) -> RestackReport:
        """
        :return: What became of every branch of the stack.
        """
        self._fetch()
        with ScratchWorktree.added_to(git=self.remote.git) as worktree:
            for pull_request in self.stack.pull_requests:
                if pull_request.head.branch not in self.outcomes:
                    self._restack(worktree=worktree, pull_request=pull_request)
            self._publish()
            self._move_local_branches_to_published()
        self._retarget_landed_bases()
        return RestackReport(
            root=self.stack.root,
            branches=tuple(
                self.outcomes[pull_request.head.branch]
                for pull_request in self.stack.pull_requests
            ),
        )

    # %% reading what is published

    def _fetched(self, *, branch: Branch[Repository]) -> RemoteBranch[Remote]:
        """
        :param branch: A branch of the stack, or its root.
        :return: The same branch of :attr:`remote`, whose fetch keeps it locally.
        """
        return RemoteBranch(repository=self.remote, name=branch.name)

    def _fetch(self) -> None:
        """
        Fetch the root, every branch of the stack and the head of every landed base a
        branch's work follows, then read where each branch is published and kept
        locally.
        """
        git = self.remote.git
        branches = (
            self.stack.root,
            *(pull_request.head.branch for pull_request in self.stack.pull_requests),
        )
        landed_heads = {
            PullRequestReference(
                repository=self.stack.repository,
                number=pull_request.landed_bases[0].number,
            ).head_reference
            for pull_request in self.stack.pull_requests
            if pull_request.landed_bases
        }
        git.fetch(
            *(
                f"+{branch.reference}:{self._fetched(branch=branch).local_reference}"
                for branch in branches
            ),
            *sorted(landed_heads),
            remote=self.remote.location,
            options=(GitOption.NO_TAGS,),
        )
        for pull_request in self.stack.pull_requests:
            head = pull_request.head.branch
            self.published[head] = GitCommit(
                object_hash=git.commit_at(
                    reference=self._fetched(branch=head).local_reference
                )
            )
            local = git.local_commit(branch=head.name)
            self.local_before[head] = GitCommit(object_hash=local) if local else None

    # %% rebasing

    def _restack(
        self, *, worktree: GitCommandRunner, pull_request: StackedPullRequest
    ) -> None:
        """
        Rebase one branch and conclude it, and those above it when it is left behind.

        :param worktree: The worktree the rebase runs in.
        :param pull_request: A pull request whose parent is the root or was rebased.
        """
        head = pull_request.head.branch
        if self._holds_unpublished_commits(branch=head):
            self._leave_behind(
                pull_request=pull_request,
                outcome=BranchRestackOutcome.LOCAL_COMMITS_UNPUBLISHED,
            )
            return
        conflict = self._rebase(
            worktree=worktree, rebase=self._rebase_of(pull_request=pull_request)
        )
        if conflict is not None:
            self._leave_behind(
                pull_request=pull_request,
                outcome=BranchRestackOutcome.CONFLICTS,
                conflicting_paths=conflict.paths,
            )
            return
        tip = GitCommit(object_hash=worktree.commit_at(reference="HEAD"))
        is_current = tip == self.published[head]
        refusal = None if is_current else self._refusal_to_move(branch=head)
        if refusal is not None:
            self._leave_behind(
                pull_request=pull_request,
                outcome=refusal.outcome,
                refusal=refusal.message,
            )
            return
        self.rebased_tips[head] = tip
        self.outcomes[head] = BranchRestack(
            pull_request=pull_request,
            outcome=BranchRestackOutcome.ALREADY_CURRENT
            if is_current
            else BranchRestackOutcome.RESTACKED,
        )

    def _holds_unpublished_commits(self, *, branch: Branch[Repository]) -> bool:
        """
        :param branch: A branch of the stack.
        :return: Whether the checkout's copy holds commits the published branch lacks.
        """
        local = self.local_before[branch]
        return local is not None and not self.remote.git.contains(
            candidate=local.object_hash, descendant=self.published[branch].object_hash
        )

    def _refusal_to_move(self, *, branch: Branch[Repository]) -> RefusalToMove | None:
        """
        :param branch: A branch of the stack.
        :return: Why git refuses to move the checkout's copy, asked by moving it to where
            it is; ``None`` when it may move or there is none.
        """
        git = self.remote.git
        local = git.local_commit(branch=branch.name)
        if local is None:
            return None
        write = git.attempt("update-ref", branch.reference, local, local)
        if not write.succeeded:
            return RefusalToMove(
                outcome=BranchRestackOutcome.LOCAL_COPY_NOT_WRITABLE,
                message=write.error_output,
            )
        if git.checked_out_branch() == branch.name:
            return self._refusal_where_held_twice(branch=branch)
        move = git.move_branch(branch=branch.name, reference=branch.reference)
        if move.succeeded:
            return None
        return RefusalToMove(
            outcome=BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
            message=move.error_output,
        )

    def _refusal_where_held_twice(
        self, *, branch: Branch[Repository]
    ) -> RefusalToMove | None:
        """
        :param branch: The branch the checkout is on.
        :return: Why it stays where another worktree has it checked out too, whose files
            would not follow; ``None`` where none has.
        """
        holding = self.remote.git.worktrees_holding(branch=branch.name)
        if len(holding) < 2:
            return None
        places = ", ".join(f"'{worktree.as_posix()}'" for worktree in holding)
        return RefusalToMove(
            outcome=BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
            message=f"'{branch.name}' is checked out in more than one worktree: {places}",
        )

    def _rebase_of(self, *, pull_request: StackedPullRequest) -> BranchRebase:
        """
        :param pull_request: A pull request whose parent is the root or was rebased.
        :return: The rebase putting its branch on what it builds on.
        """
        parent = pull_request.parent
        if self.stack.tracks(branch=parent):
            onto = self.rebased_tips[parent]
            parent_published = self.published[parent]
        else:
            onto = parent_published = GitCommit(
                object_hash=self.remote.git.commit_at(
                    reference=self._fetched(branch=parent).local_reference
                )
            )
        return BranchRebase(
            onto=onto,
            work_start=pull_request.work_start or parent_published,
            tip=self.published[pull_request.head.branch],
        )

    @staticmethod
    def _rebase(
        *, worktree: GitCommandRunner, rebase: BranchRebase
    ) -> RebaseConflict | None:
        """
        Rebase commits without moving any branch, whatever git's configuration says.

        :param worktree: The worktree the rebase runs in, left at the rebased tip.
        :param rebase: What to rebase, and onto what.
        :return: The conflict that stopped the rebase, ``None`` when it finished.
        :raises GitCommandFailed: If the rebase fails without a conflict.
        """
        finished = worktree.attempt(
            "rebase",
            GitOption.NO_UPDATE_REFERENCES,
            GitOption.DROP_EMPTY_COMMITS,
            GitOption.ONTO,
            rebase.onto.object_hash,
            rebase.work_start.object_hash,
            rebase.tip.object_hash,
        )
        if finished.succeeded:
            return None
        paths = tuple(PurePosixPath(path) for path in worktree.unmerged_paths())
        worktree.attempt("rebase", GitOption.ABORT)
        if paths:
            return RebaseConflict(paths=paths)
        raise GitCommandFailed(
            status=finished.exit_status,
            detail=finished.error_output,
            arguments=finished.arguments,
        )

    def _leave_behind(
        self,
        *,
        pull_request: StackedPullRequest,
        outcome: BranchRestackOutcome,
        conflicting_paths: tuple[PurePosixPath, ...] = (),
        refusal: str = "",
    ) -> None:
        """
        Conclude a branch that is not restacked, and every branch above it as blocked.

        :param pull_request: The branch's pull request.
        :param outcome: Why it is not restacked.
        :param conflicting_paths: The files its conflicting commit left unmerged.
        :param refusal: What git said refusing to move it.
        """
        head = pull_request.head.branch
        self.outcomes[head] = BranchRestack(
            pull_request=pull_request,
            outcome=outcome,
            conflicting_paths=conflicting_paths,
            refusal=refusal,
        )
        self._block_above(branch=head, blocking_branch=head)

    def _block_above(
        self, *, branch: Branch[Repository], blocking_branch: Branch[Repository]
    ) -> None:
        """
        Conclude every branch stacked on *branch* not yet concluded as blocked by
        *blocking_branch*.
        """
        for child in self.stack.children_of(branch=branch):
            head = child.head.branch
            if head in self.outcomes:
                continue
            self.outcomes[head] = BranchRestack(
                pull_request=child,
                outcome=BranchRestackOutcome.BLOCKED_BY_BRANCH_BELOW,
                blocking_branch=blocking_branch,
            )
            self._block_above(branch=head, blocking_branch=blocking_branch)

    # %% publishing

    def _publish(self) -> None:
        """
        Push every restacked branch in one atomic push, each leased on the commit it was
        fetched at; when the remote refuses, conclude them all refused instead.
        """
        moved = [
            branch
            for branch, restack in self.outcomes.items()
            if restack.outcome is BranchRestackOutcome.RESTACKED
        ]
        if not moved:
            return
        push = self.remote.git.attempt(
            "push",
            GitOption.QUIET,
            GitOption.ATOMIC,
            *(
                CommitLease(
                    reference=head.reference, commit=self.published[head]
                ).option
                for head in moved
            ),
            GitOption.END_OF_OPTIONS,
            self.remote.location,
            *(
                f"{self.rebased_tips[head].object_hash}:{head.reference}"
                for head in moved
            ),
        )
        if push.succeeded:
            return
        for head in moved:
            self.outcomes[head] = replace(
                self.outcomes[head],
                outcome=BranchRestackOutcome.PUSH_REFUSED,
                refusal=push.error_output,
            )

    def _move_local_branches_to_published(self) -> None:
        """
        Move the checkout's copy of every branch published, reporting each that cannot
        follow.
        """
        for branch, restack in self.outcomes.items():
            if restack.outcome is not BranchRestackOutcome.RESTACKED:
                continue
            refusal = self._move_local_copy(branch=branch)
            if not refusal:
                continue
            self.outcomes[branch] = replace(
                restack,
                unmoved_local_copy=UnmovedLocalCopy(
                    reason=refusal,
                    moving_command=(
                        "rebase",
                        GitOption.ONTO,
                        self.rebased_tips[branch].object_hash,
                        self.published[branch].object_hash,
                        branch.name,
                    ),
                ),
            )

    def _move_local_copy(self, *, branch: Branch[Repository]) -> str:
        """
        Move the checkout's copy of a branch to its rebased commit, with the files where
        it is checked out, unless somebody moved it since the restack began.

        :param branch: A published branch of the stack.
        :return: What git said refusing, empty when the copy moved.
        """
        git = self.remote.git
        refusal = self._refusal_to_move(branch=branch)
        if refusal is not None:
            return refusal.message
        before, tip = self.local_before[branch], self.rebased_tips[branch].object_hash
        guard = before.object_hash if before else ""
        if git.checked_out_branch() != branch.name:
            move = git.attempt("update-ref", branch.reference, tip, guard)
            return "" if move.succeeded else move.error_output
        unmoved = git.attempt("update-ref", branch.reference, guard, guard)
        if not unmoved.succeeded:
            return unmoved.error_output
        checkout = git.attempt(
            "checkout",
            GitOption.QUIET,
            GitOption.NO_OVERWRITE_IGNORED,
            GitOption.MOVE_AND_CHECK_OUT,
            branch.name,
            tip,
        )
        # A hook of the project's may fail the checkout once the branch has moved.
        moved = git.local_commit(branch=branch.name) == tip
        return "" if moved else checkout.error_output

    def _retarget_landed_bases(self) -> None:
        """
        Retarget every pull request whose base landed onto the branch it now builds on,
        once its branch builds on it.
        """
        for pull_request in self.stack.pull_requests:
            head = pull_request.head.branch
            restack = self.outcomes[head]
            if not pull_request.landed_bases or restack.needs_attention:
                continue
            parent = pull_request.parent
            self.client.send(
                write=PullRequestBase(
                    repository=self.stack.repository,
                    number=pull_request.number,
                    base=parent,
                )
            )
            self.outcomes[head] = replace(restack, retargeted_base=parent)
