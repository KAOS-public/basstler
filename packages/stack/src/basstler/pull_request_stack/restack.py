"""
Restacking a stack: rebasing each branch onto what it builds on with
``git rebase --update-refs``, publishing every moved branch under a lease, and
retargeting each pull request whose base landed.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import PurePosixPath

from basstler.git.branch import Branch
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git.worktree import DetachedCheckout, ScratchWorktree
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
    The files its conflicting commit left unmerged, for :attr:`BranchRestackOutcome.CONFLICTS`.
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
    What the remote said refusing the push, for :attr:`BranchRestackOutcome.PUSH_REFUSED`,
    or git naming the worktree, for :attr:`BranchRestackOutcome.CHECKED_OUT_ELSEWHERE`.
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


# %% a chain of branches rebased at once


@dataclass(frozen=True, kw_only=True)
class RebasedChain:
    """
    Branches rebased by one ``git rebase --update-refs``: each the parent of the next.
    """

    pull_requests: tuple[StackedPullRequest, ...]
    """
    The chain's pull requests, bottom first.
    """

    onto: GitCommit
    """
    The commit the bottom branch is rebased onto.
    """

    work_start: GitCommit
    """
    The commit the bottom branch's own work follows.
    """


@dataclass(frozen=True, kw_only=True)
class RebaseConflict:
    """
    Where a rebase stopped on a conflict.
    """

    commit: GitCommit
    """
    The commit whose replay conflicted.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files it left unmerged.
    """


class RebaseState(StrEnum):
    """
    The references git keeps while a rebase is stopped.
    """

    STOPPED_AT = "REBASE_HEAD"
    """
    The commit the rebase stopped replaying.
    """


# %% the restack


@dataclass(kw_only=True)
class StackRestack:
    """
    Restacks one stack from the checkout :attr:`remote` is reached from: every branch is
    rebased onto what it builds on in a worktree of its own, and only what moved is
    published.
    """

    stack: PullRequestStack
    """
    The stack to restack.
    """

    remote: Remote
    """
    The remote holding the stack's branches, which they are fetched from and pushed to;
    its checkout is left on its branch and with its files.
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

    refused_moves: dict[Branch[Repository], str] = field(default_factory=dict)
    """
    What git said refusing to move each branch another worktree has checked out, or is
    rebasing or bisecting.
    """

    local_moves: dict[Branch[Repository], GitCommit] = field(default_factory=dict)
    """
    The commit the restack last put the checkout's copy of each branch at that it moved.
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
        with (
            DetachedCheckout.detaching(git=self.remote.git),
            ScratchWorktree.added_to(git=self.remote.git) as worktree,
        ):
            self._set_local_branches_to_published()
            for pull_request in self.stack.pull_requests:
                if pull_request.head.branch not in self.outcomes:
                    self._restack_chain(
                        worktree=worktree, chain=self._chain_from(bottom=pull_request)
                    )
            self._publish()
            self._restore_local_branches_not_published()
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
        branch's work follows, then read where each branch is published and kept locally.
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
            GitOption.NO_TAGS,
            *(
                f"+{branch.reference}:{self._fetched(branch=branch).local_reference}"
                for branch in branches
            ),
            *sorted(landed_heads),
            remote=self.remote.location,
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

    def _set_local_branches_to_published(self) -> None:
        """
        Put every branch's local copy where it is published, except one checked out in
        another worktree and one holding commits the published branch lacks: that branch
        and those above it are concluded.
        """
        git = self.remote.git
        for pull_request in self.stack.pull_requests:
            head = pull_request.head.branch
            published = self.published[head]
            local = self.local_before[head]
            if local is not None and not git.contains(
                candidate=local.object_hash, descendant=published.object_hash
            ):
                self.outcomes[head] = BranchRestack(
                    pull_request=pull_request,
                    outcome=BranchRestackOutcome.LOCAL_COMMITS_UNPUBLISHED,
                )
                self._block_above(branch=head, blocking_branch=head)
                continue
            move = git.move_branch(branch=head.name, commit=published.object_hash)
            if move.succeeded:
                self.local_moves[head] = published
            else:
                self.refused_moves[head] = move.error_output

    # %% rebasing

    def _chain_from(self, *, bottom: StackedPullRequest) -> RebasedChain:
        """
        :param bottom: A pull request whose parent is the root or was rebased.
        :return: It and, while the top has a child published on top of its published
            commit, that child; a branch checked out elsewhere ends its chain.
        """
        git = self.remote.git
        chain = [bottom]
        while children := [
            child
            for child in self.stack.children_of(branch=chain[-1].head.branch)
            if chain[-1].head.branch not in self.refused_moves
            and child.head.branch not in self.outcomes
            and child.work_start is None
            and git.contains(
                candidate=self.published[chain[-1].head.branch].object_hash,
                descendant=self.published[child.head.branch].object_hash,
            )
        ]:
            chain.append(children[0])
        parent = bottom.parent
        if self.stack.tracks(branch=parent):
            onto = self.rebased_tips[parent]
            parent_published = self.published[parent]
        else:
            onto = parent_published = GitCommit(
                object_hash=git.commit_at(
                    reference=self._fetched(branch=parent).local_reference
                )
            )
        return RebasedChain(
            pull_requests=tuple(chain),
            onto=onto,
            work_start=bottom.work_start or parent_published,
        )

    def _restack_chain(
        self, *, worktree: GitCommandRunner, chain: RebasedChain
    ) -> None:
        """
        Rebase a chain; on a conflict, conclude the branch whose commit conflicts and
        those above it, and rebase the part of the chain below it again.

        :param worktree: The worktree the rebases run in.
        :param chain: The branches to rebase.
        """
        while chain.pull_requests:
            conflict = self._rebase(worktree=worktree, chain=chain)
            if conflict is None:
                for pull_request in chain.pull_requests:
                    self._conclude_rebased(worktree=worktree, pull_request=pull_request)
                return
            index, conflicting = next(
                (index, pull_request)
                for index, pull_request in enumerate(chain.pull_requests)
                if self.remote.git.contains(
                    candidate=conflict.commit.object_hash,
                    descendant=self.published[pull_request.head.branch].object_hash,
                )
            )
            head = conflicting.head.branch
            self.outcomes[head] = BranchRestack(
                pull_request=conflicting,
                outcome=BranchRestackOutcome.CONFLICTS,
                conflicting_paths=conflict.paths,
            )
            self._block_above(branch=head, blocking_branch=head)
            chain = replace(chain, pull_requests=chain.pull_requests[:index])

    def _rebase(
        self, *, worktree: GitCommandRunner, chain: RebasedChain
    ) -> RebaseConflict | None:
        """
        Rebase the chain's top with ``--update-refs``, then put back every other local
        branch it moved; a conflicting rebase is aborted and moves nothing. Of a branch
        checked out elsewhere only the published commit is rebased, not the branch.

        :param worktree: The worktree the rebase runs in.
        :param chain: The branches to rebase.
        :return: The conflict that stopped the rebase, ``None`` when it finished.
        :raises GitCommandFailed: If the rebase fails without a conflict.
        """
        top = chain.pull_requests[-1].head
        published_top = self.published[top.branch].object_hash
        before = self._local_commits(
            GitOption.MERGED.join_value(value=published_top),
            GitOption.NO_MERGED.join_value(value=chain.work_start.object_hash),
        )
        rebase = worktree.attempt(
            "rebase",
            GitOption.UPDATE_REFERENCES,
            GitOption.DROP_EMPTY_COMMITS,
            GitOption.ONTO,
            chain.onto.object_hash,
            chain.work_start.object_hash,
            published_top if top.branch in self.refused_moves else top.name,
        )
        if rebase.succeeded:
            self._restore_branches_outside(
                chain=chain,
                before=before,
                rebased=worktree.commit_at(reference="HEAD"),
            )
            return None
        paths = tuple(PurePosixPath(path) for path in worktree.unmerged_paths())
        stopped_at = worktree.commit_or_none(reference=RebaseState.STOPPED_AT)
        worktree.attempt("rebase", GitOption.ABORT)
        if paths and stopped_at is not None:
            return RebaseConflict(commit=GitCommit(object_hash=stopped_at), paths=paths)
        raise GitCommandFailed(
            status=rebase.exit_status,
            detail=rebase.error_output,
            arguments=rebase.arguments,
        )

    def _local_commits(self, *selection: str) -> dict[str, str]:
        """
        :param selection: The options selecting local branches by their commit.
        :return: The object hash of the commit each of them is at, by its name.
        """
        listed = self.remote.git.run(
            "for-each-ref",
            *selection,
            GitOption.REFERENCE_AND_OBJECT_FORMAT,
            Branch.namespace,
        )
        return dict(
            line.removeprefix(f"{Branch.namespace}/").split(" ", 1)
            for line in listed.splitlines()
        )

    def _restore_branches_outside(
        self, *, chain: RebasedChain, before: dict[str, str], rebased: str
    ) -> None:
        """
        Put back every local branch the rebase of a chain moved that is not the chain's.

        :param chain: The rebased branches.
        :param before: The object hash of the commit every local branch on the chain's
            own work was at before, by its name.
        :param rebased: The object hash of the chain's rebased top.
        """
        chain_names = {pull_request.head.name for pull_request in chain.pull_requests}
        after = self._local_commits(GitOption.MERGED.join_value(value=rebased))
        for name in before.keys() & after.keys() - chain_names:
            self.remote.git.restore_branch(
                branch=name, commit=before[name], moved_to=after[name]
            )

    def _conclude_rebased(
        self, *, worktree: GitCommandRunner, pull_request: StackedPullRequest
    ) -> None:
        """
        :param worktree: The worktree the rebase ran in.
        :param pull_request: A pull request whose branch was rebased without conflict.
        """
        head = pull_request.head.branch
        is_held = head in self.refused_moves
        tip = GitCommit(
            object_hash=worktree.commit_at(
                reference="HEAD" if is_held else head.reference
            )
        )
        if is_held and tip != self.published[head]:
            self.outcomes[head] = BranchRestack(
                pull_request=pull_request,
                outcome=BranchRestackOutcome.CHECKED_OUT_ELSEWHERE,
                refusal=self.refused_moves[head],
            )
            self._block_above(branch=head, blocking_branch=head)
            return
        if not is_held:
            self.local_moves[head] = tip
        self.rebased_tips[head] = tip
        self.outcomes[head] = BranchRestack(
            pull_request=pull_request,
            outcome=BranchRestackOutcome.RESTACKED
            if tip != self.published[head]
            else BranchRestackOutcome.ALREADY_CURRENT,
        )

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
                GitOption.FORCE_WITH_LEASE.join_value(
                    value=f"{head.name}:{self.published[head].object_hash}"
                )
                for head in moved
            ),
            self.remote.location,
            *(f"{head.reference}:{head.reference}" for head in moved),
        )
        if push.succeeded:
            return
        for head in moved:
            self.outcomes[head] = replace(
                self.outcomes[head],
                outcome=BranchRestackOutcome.PUSH_REFUSED,
                refusal=push.error_output,
            )

    def _restore_local_branches_not_published(self) -> None:
        """
        Put the local copy of every branch the restack moved but did not publish back
        where it was.
        """
        for branch, moved_to in self.local_moves.items():
            if self.outcomes[branch].outcome is BranchRestackOutcome.RESTACKED:
                continue
            local = self.local_before[branch]
            self.remote.git.restore_branch(
                branch=branch.name,
                commit=local.object_hash if local else None,
                moved_to=moved_to.object_hash,
            )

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
