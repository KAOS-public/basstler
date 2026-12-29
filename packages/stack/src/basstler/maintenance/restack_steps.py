"""
What a restack does to one branch, one step at a time.

A step either concludes the branch - returning the outcome its owner acts on - or lets
the next one run. The order they run in is the procedure itself, and lives with the pass
that runs them rather than here.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from typing import Annotated, Any

from basstler.git.commands import (
    CommitTrailer,
    GitCommandResult,
    GitCommandRunner,
    IntegrationStrategy,
    ProposedPush,
)
from basstler.git_vocabulary.option import GitOption
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git.worktree import BranchInUse
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.constants import MaintenanceText, MergeableState
from basstler.github.pull_request_record import (
    PullRequestField,
)
from basstler.github.repository_access import ForkPullRequests
from basstler.github.wire_form import CommitObjectHash
from basstler.maintenance.posts import MaintenanceHandBackPost
from basstler.pull_request_stack.restack import UnmovedLocalCopy
from basstler.stack.commit_move import (
    CommitMoveAction,
    CommitMoveChecks,
    ProposedCommitMove,
    RefusalReason,
)
from basstler.stack.label_write import LabelWrite
from basstler.stack.model import ParentSituation, Stack, StackBranch
from basstler.stack.settings import Configuration

# %% what became of one branch


class RestackOutcome(StrEnum):
    """
    What became of one branch during a restack.
    """

    PUSHED = "pushed"
    """
    Its parent was integrated and the result published.
    """

    UP_TO_DATE = "up-to-date"
    """
    Its parent's tip was already contained in it.
    """

    CONFLICT = "conflict"
    """
    Its parent could not be integrated cleanly; nothing was published.
    """

    INTEGRATION_FAILED = "integration-failed"
    """
    Integrating its parent failed without conflicting on anything, so the branch is not
    the thing to fix and its owner was not told; nothing was published.
    """

    REFUSED = "refused"
    """
    Move check refused the push; nothing was published.
    """

    PUSH_REJECTED = "push-rejected"
    """
    The fork rejected the push, so the branch moved under this pass; nothing was
    published, and nothing was forced over whatever moved it.
    """

    WITHHELD = "withheld"
    """
    What a previous pass handed it back for still stands, or GitHub has not worked out
    whether it does, so it was left untouched rather than re-reported.
    """

    BLOCKED_BY_ANCESTOR = "blocked-by-ancestor"
    """
    A branch below it was left unpublished this pass, so its parent's tip is not what
    the pass meant it to hold; it was not attempted, and nothing was published.
    """

    PARENT_GONE = "parent-gone"
    """
    Nothing this stack can see carries its parent's commits, so there is no base to
    build on; nothing was published.
    """

    UNPUBLISHED_LOCAL_COMMITS = "unpublished-local-commits"
    """
    The checkout holds commits on it that the fork lacks, which restacking from the
    fork's copy would drop; it was left as it is and nothing was published.
    """

    @property
    def blocks_branches_above(self) -> bool:
        """
        :return: Whether the branch was left without its parent's tip because of
            something about the branch itself, so the branches stacked on it cannot take
            what the pass meant them to. An :attr:`INTEGRATION_FAILED` is the pass's own
            environment, which the branches above report for themselves.
        """
        return self in {
            RestackOutcome.CONFLICT,
            RestackOutcome.REFUSED,
            RestackOutcome.PUSH_REJECTED,
            RestackOutcome.WITHHELD,
            RestackOutcome.BLOCKED_BY_ANCESTOR,
            RestackOutcome.PARENT_GONE,
            RestackOutcome.UNPUBLISHED_LOCAL_COMMITS,
        }


@dataclass(frozen=True, kw_only=True)
class BranchOutcome:
    """
    What became of one branch, in terms its owner can act on.
    """

    branch: str
    """
    The branch this is about.
    """

    parent: str
    """
    The branch whose tip was to be integrated into it.
    """

    strategy: IntegrationStrategy
    """
    How the parent was to be integrated.
    """

    outcome: RestackOutcome
    """
    What became of it.
    """

    conflicting_paths: tuple[str, ...] = ()
    """
    The paths that conflicted, empty unless the outcome is a conflict.
    """

    refusals: tuple[RefusalReason, ...] = ()
    """
    Why the push was refused, empty unless the outcome is a refusal.
    """

    pushed_commit: Annotated[GitCommit | None, CommitObjectHash()] = None
    """
    The commit published, absent unless the outcome is a push.
    """

    explanation: str | None = None
    """
    Why this outcome happened in words its owner can act on, absent unless the outcome
    carries one.
    """

    reported_at: str | None = None
    """
    URL of the comment telling this branch's owner about it, absent unless one was
    posted.
    """

    blocking_ancestor: str | None = None
    """
    The branch below this one that was left unpublished, absent unless the outcome is
    :attr:`RestackOutcome.BLOCKED_BY_ANCESTOR`.
    """

    unmoved_local_copy: UnmovedLocalCopy | None = None
    """
    This repository's own copy of the branch where it was not moved to what was
    published, absent unless the outcome is a push.
    """


# %% who answers a collision


@dataclass(frozen=True, kw_only=True)
class ConflictResponse(ABC):
    """
    What becomes of a branch whose parent could not be integrated cleanly, which a pass
    never resolves itself.
    """

    @classmethod
    def chosen_for(cls, *, stacked_on: str | None) -> ConflictResponse:
        """
        The response a pass answers its collisions through.

        :param stacked_on: The branch whose subtree is being restacked, or ``None`` when
            the whole board is.
        :return: The response to answer through.
        """
        if stacked_on is None:
            return TellTheBranchOwner()
        return LeaveItToTheCaller()

    @abstractmethod
    def answer(
        self, *, restacking: BranchUnderRestack, conflicting_paths: Sequence[str]
    ) -> BranchOutcome:
        """
        Conclude the branch that could not take its parent's tip.

        :param restacking: The branch being restacked.
        :param conflicting_paths: The paths that conflicted.
        :return: The outcome concluding the branch.
        """

    @abstractmethod
    def answer_gone_parent(self, *, restacking: BranchUnderRestack) -> BranchOutcome:
        """
        Conclude the branch whose parent's commits are in nothing the stack can see.

        :param restacking: The branch being restacked.
        :return: The outcome concluding the branch.
        """


@dataclass(frozen=True, kw_only=True)
class TellTheBranchOwner(ConflictResponse):
    """
    Labels the branch and comments on its pull request, the label making the next pass
    withhold the branch rather than report the same collision again.
    """

    def answer(
        self, *, restacking: BranchUnderRestack, conflicting_paths: Sequence[str]
    ) -> BranchOutcome:
        """:param restacking: The branch being restacked.
        :param conflicting_paths: The paths that conflicted.
        :return: The outcome, carrying where its owner was told."""
        return restacking.concluded(
            outcome=RestackOutcome.CONFLICT,
            conflicting_paths=conflicting_paths,
            reported_at=restacking.hand_back(
                report=restacking.write_conflict_report(
                    conflicting_paths=conflicting_paths
                )
            ),
        )

    def answer_gone_parent(self, *, restacking: BranchUnderRestack) -> BranchOutcome:
        """:param restacking: The branch being restacked.
        :return: The outcome, carrying where its owner was told; a withheld one when a
            previous pass told them already."""
        if restacking.gone_parent_is_reported:
            return restacking.concluded(
                outcome=RestackOutcome.WITHHELD,
                explanation=f"{restacking.gone_parent_explanation}, as in a previous "
                "pass",
            )
        return restacking.concluded(
            outcome=RestackOutcome.PARENT_GONE,
            explanation=restacking.gone_parent_explanation,
            reported_at=restacking.hand_back(
                report=restacking.write_gone_parent_report()
            ),
        )


@dataclass(frozen=True, kw_only=True)
class LeaveItToTheCaller(ConflictResponse):
    """
    Returns the collision without writing anything to the fork.

    What a pass over one named subtree owes it instead: the caller named that subtree
    because a fix they just made is what the parent carries, so they are present, the
    judgement is theirs, and both writes would be addressed to themselves.
    """

    def answer(
        self, *, restacking: BranchUnderRestack, conflicting_paths: Sequence[str]
    ) -> BranchOutcome:
        """:param restacking: The branch being restacked.
        :param conflicting_paths: The paths that conflicted.
        :return: The outcome, naming the branch, its parent and what collided."""
        return restacking.concluded(
            outcome=RestackOutcome.CONFLICT, conflicting_paths=conflicting_paths
        )

    def answer_gone_parent(self, *, restacking: BranchUnderRestack) -> BranchOutcome:
        """:param restacking: The branch being restacked.
        :return: The outcome, naming the branch and the base that leads nowhere."""
        return restacking.concluded(
            outcome=RestackOutcome.PARENT_GONE,
            explanation=restacking.gone_parent_explanation,
        )


@dataclass(frozen=True, kw_only=True)
class BranchUnderRestack:
    """
    One branch's restack, and everything a step needs to carry it out.
    """

    branch: StackBranch
    """
    The branch being restacked.
    """

    parent: str
    """
    The branch whose tip is to be integrated into it.
    """

    strategy: IntegrationStrategy
    """
    How that parent is to be integrated, which is also what authorises a rewrite.
    """

    stack: Stack
    """
    The derived stack it belongs to.
    """

    git: GitCommandRunner
    """
    The runner to execute through.
    """

    fork: ForkPullRequests
    """
    The fork, read for conflict state and written to when reporting.
    """

    checks: CommitMoveChecks
    """
    The checks its push is put through.
    """

    conflict_response: ConflictResponse = field(default_factory=TellTheBranchOwner)
    """
    How a collision with the parent is answered.
    """

    @property
    def configuration(self) -> Configuration:
        """:return: The resolved configuration."""
        return self.stack.configuration

    @property
    def branch_reference(self) -> UnresolvedRevision:
        """:return: Where this checkout keeps the fork's copy of this branch."""
        return self.configuration.reference_on_fork(name=self.branch.name)

    @cached_property
    def published_commit(self) -> GitCommit:
        """
        The commit the fork had this branch at when the restack first asked, which every
        step starts from and the only one the push may replace.
        """
        return self.git.commit_at(revision=self.branch_reference)

    @property
    def parent_reference(self) -> UnresolvedRevision:
        """:return: The fork's copy of the parent being integrated."""
        return self.configuration.reference_on_fork(name=self.parent)

    @property
    def merge_message(self) -> str:
        """:return: The message of the merge integrating the parent, marked as the
        restack's own by :attr:`CommitTrailer.RESTACKED_PARENT` and
        :attr:`CommitTrailer.RESTACKED_PARENT_COMMIT`."""
        return (
            f"Merge {self.parent_reference} into {self.branch.name}\n\n"
            f"{CommitTrailer.RESTACKED_PARENT}: {self.parent_reference}\n"
            f"{CommitTrailer.RESTACKED_PARENT_COMMIT}: "
            f"{self.git.commit_at(revision=self.parent_reference)}"
        )

    def concluded(self, *, outcome: RestackOutcome, **detail: Any) -> BranchOutcome:
        """
        Finish this branch with an outcome its owner can act on.

        :param outcome: What became of it.
        :param detail: Whatever that outcome carries.
        :return: The outcome, naming this branch and its parent.
        """
        return BranchOutcome(
            branch=self.branch.name,
            parent=self.parent,
            strategy=self.strategy,
            outcome=outcome,
            **detail,
        )

    def move_local_copy(
        self, *, before: GitCommit | None, pushed: GitCommit
    ) -> UnmovedLocalCopy | None:
        """
        Move this repository's own copy of the branch to what was published, making one
        where there was none.

        :param before: The commit the copy was at when the restack began, ``None`` when
            there was none.
        :param pushed: The commit published.
        :return: The copy where it stays as it is, otherwise ``None``.
        """
        local = self.git.local_commit(branch=self.branch.name)
        if local == pushed or (local is None and before is not None):
            return None
        reason = self._reason_to_leave_local_copy(before=before, local=local)
        if reason is None:
            move = self.git.move_branch(branch=self.branch.name, commit=pushed)
            if move.succeeded and before is None:
                self.git.follow_remote_branch(
                    branch=self.branch.name, remote=self.configuration.fork_remote
                )
            if move.succeeded:
                return None
            reason = move.error_output
        return UnmovedLocalCopy(
            reason=reason,
            moving_command=(
                GitSubcommand.REBASE,
                GitOption.ONTO,
                str(pushed),
                str(self.published_commit),
                self.branch.name,
            ),
        )

    def _reason_to_leave_local_copy(
        self, *, before: GitCommit | None, local: GitCommit | None
    ) -> str | None:
        """
        :param before: The commit the copy was at when the restack began.
        :param local: The commit it is at now.
        :return: Why moving it would lose work or change files under somebody, ``None``
            when it may move.
        """
        if local != before:
            return f"it moved to {local} during the pass"
        # Git itself refuses to move a branch in use only from version 2.38 on.
        using = self.git.worktrees_using(branch=self.branch.name)
        if using:
            return f"it {BranchInUse(worktrees=using).explanation}"
        if local is not None and not self.git.contains(
            candidate=local, descendant=self.published_commit
        ):
            return f"it holds commits the fork's branch no longer has (at {local})"
        return None

    @property
    def gone_parent_explanation(self) -> str:
        """:return: Why there is nothing to build this branch on, in words its owner can
        act on."""
        return (
            f"its base '{self.parent}' is in neither the upstream base nor any other "
            f"open branch"
        )

    @property
    def conflict_resolution(self) -> str:
        """:return: How this branch's owner resolves and publishes a conflict, which
        depends on whether the pass merges or rebases it."""
        advice = (
            MaintenanceText.REBASE_RESOLUTION
            if self.strategy is IntegrationStrategy.REBASE
            else MaintenanceText.MERGE_RESOLUTION
        )
        return advice.format(parent=self.parent)

    def write_conflict_report(
        self, *, conflicting_paths: Sequence[str]
    ) -> MaintenanceHandBackPost:
        """
        Write the comment telling this branch's owner that integrating the parent conflicts.

        :param conflicting_paths: The paths that conflicted.
        :return: The comment.
        """
        return MaintenanceHandBackPost(
            addressed_to=self.branch.owner_address.strip(),
            needs_resolution=f"Integrating `{self.parent}` into `{self.branch.name}` "
            "conflicts, so this branch was left untouched and skipped.",
            what_to_do=f"{self.conflict_resolution} This branch is labelled "
            f"`{self.configuration.needs_resolution_label}` so later passes skip it "
            "rather than re-reporting the same conflict; the label is cleared "
            "automatically once it merges cleanly again, and the branch rejoins the "
            "pass.",
            conflicting_files="\n".join(f"- `{path}`" for path in conflicting_paths),
        )

    def write_gone_parent_report(self) -> MaintenanceHandBackPost:
        """
        Write the comment telling this branch's owner that its base leads nowhere.

        :return: The comment.
        """
        return MaintenanceHandBackPost(
            addressed_to=self.branch.owner_address.strip(),
            needs_resolution=f"This branch is based on `{self.parent}`, whose commits "
            "are neither in the upstream base nor in any other open branch of the "
            "stack, so there is nothing to retarget it at.",
            what_to_do="Rebase it onto whatever superseded that base, or close this "
            "pull request if the work went with it. Nothing was changed here. This "
            f"branch is labelled `{self.configuration.needs_resolution_label}` so "
            "later passes skip it, and it rejoins the pass once its base leads "
            "somewhere again.",
        )

    @property
    def gone_parent_is_reported(self) -> bool:
        """:return: Whether the branch is handed back to its owner and a comment told
        them that this parent is gone."""
        if self.configuration.needs_resolution_label not in self.branch.labels:
            return False
        finding = self.write_gone_parent_report().needs_resolution
        return any(
            MaintenanceHandBackPost.opens_with_marker(markdown=body) and finding in body
            for body in self.fork.comment_bodies(number=self.branch.pull_request_number)
        )

    def hand_back(self, *, report: MaintenanceHandBackPost) -> str:
        """
        Hand this branch back to its owner: label it, then tell them why.

        The label is what makes a later pass withhold the branch rather than re-report
        the same thing, so the two always happen together.

        :param report: The comment to post.
        :return: The URL of the comment posted.
        """
        self.fork.replace_labels(
            number=self.branch.pull_request_number,
            labels=LabelWrite.replacing(
                current=self.branch.labels,
                added=[self.configuration.needs_resolution_label],
            ).labels,
        )
        return self.fork.add_comment(
            number=self.branch.pull_request_number, post=report
        )


# %% merges a restack replaces


@dataclass(frozen=True, kw_only=True)
class SupersededMerges:
    """
    The merges at a branch's tip a restack made, carrying both :class:`CommitTrailer`
    trailers, whose content merging their two parents reproduces and that bring in nothing
    the parent and the branch's own line do not hold.
    """

    git: GitCommandRunner
    """
    The runner to read history through.
    """

    parent_reference: UnresolvedRevision
    """
    The fork's copy of the parent about to be integrated.
    """

    def replacement_start_points(self, *, tip: GitCommit) -> list[GitCommit]:
        """
        :param tip: The branch's published tip.
        :return: The commit beneath each superseded merge at *tip*, deepest first, so a
            merge onto the first replaces them all; empty when *tip* is not one.
        """
        start_points = []
        commit = tip
        while self.is_superseded(commit=commit):
            commit = self.git.parents_of(revision=commit)[0]
            start_points.append(commit)
        return start_points[::-1]

    def is_superseded(self, *, commit: GitCommit) -> bool:
        """:param commit: A commit on the branch's own line.
        :return: Whether it is a restack's merge the parent's current tip supersedes."""
        match self.git.parents_of(revision=commit):
            case (own_line, merged_in):
                return (
                    self.git.trailer_value(
                        revision=commit, trailer=CommitTrailer.RESTACKED_PARENT
                    )
                    != ""
                    and self.git.trailer_value(
                        revision=commit, trailer=CommitTrailer.RESTACKED_PARENT_COMMIT
                    )
                    == merged_in.object_hash
                    and not self.git.contains(
                        candidate=own_line, descendant=self.parent_reference
                    )
                    and self.git.adds_only_merges(
                        self.parent_reference, own_line, candidate=merged_in
                    )
                    and self.git.automatic_merge_tree(first=own_line, second=merged_in)
                    == self.git.tree_of(revision=commit)
                )
            case _:
                return False


# %% the steps themselves


@dataclass(frozen=True, kw_only=True)
class RestackStep(ABC):
    """
    One step of a branch's restack, which either concludes the branch with an outcome or
    returns nothing to let the next step run.
    """

    @abstractmethod
    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """
        Carry out this step.

        :param restacking: The branch being restacked.
        :return: The outcome concluding the branch, or ``None`` to continue.
        """


@dataclass(frozen=True, kw_only=True)
class WithholdBranchStillConflicting(RestackStep):
    """
    Leaves a branch alone while what an earlier pass handed it back for still stands.

    Clears the label as a side effect when it does not, since that is what lets the
    branch rejoin the pass without anybody remembering to remove it by hand. A branch
    whose parent is gone keeps it, for :class:`ReportAParentThatIsGone` to conclude.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: A withheld outcome while there is a reason to, otherwise ``None``."""
        branch = restacking.branch
        label = restacking.configuration.needs_resolution_label
        if label not in branch.labels:
            return None
        state = PullRequestField.MERGEABLE_STATE.read(
            record=restacking.fork.pull_request(number=branch.pull_request_number),
            number=branch.pull_request_number,
        )
        if state == MergeableState.DIRTY:
            return restacking.concluded(
                outcome=RestackOutcome.WITHHELD,
                explanation="still conflicted against its base since a previous pass",
            )
        parent = restacking.stack.effective_parent(branch=branch)
        if parent.situation is ParentSituation.GONE:
            return None
        if state in (None, MergeableState.UNKNOWN):
            return restacking.concluded(
                outcome=RestackOutcome.WITHHELD,
                explanation="handed back in a previous pass, and GitHub has not worked "
                "out yet whether it conflicts with its base",
            )
        restacking.fork.replace_labels(
            number=branch.pull_request_number,
            labels=LabelWrite.replacing(current=branch.labels, removed=[label]).labels,
        )
        return None


@dataclass(frozen=True, kw_only=True)
class ReportAParentThatIsGone(RestackStep):
    """
    Hands back a branch whose base's pull request closed without merging, for its owner to
    name what replaces it.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: A gone-parent outcome when nothing carries its base, otherwise
            ``None``."""
        situation = restacking.stack.effective_parent(
            branch=restacking.branch
        ).situation
        if situation is not ParentSituation.GONE:
            return None
        return restacking.conflict_response.answer_gone_parent(restacking=restacking)


@dataclass(frozen=True, kw_only=True)
class SkipBranchAlreadyCurrent(RestackStep):
    """
    Leaves a branch alone when its parent's tip is already contained in it.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: An up-to-date outcome when nothing has to move, otherwise ``None``."""
        if restacking.git.contains(
            candidate=restacking.parent_reference,
            descendant=restacking.published_commit,
        ):
            return restacking.concluded(outcome=RestackOutcome.UP_TO_DATE)
        return None


@dataclass(frozen=True, kw_only=True)
class LeaveUnpublishedLocalCommits(RestackStep):
    """
    Leaves a branch alone while the checkout holds commits on it that the fork lacks.

    A restack starts from the fork's copy, so what it publishes would lack anything only
    the checkout has, such as a resolved conflict not yet pushed.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: An unpublished-local-commits outcome when the checkout's copy is not
            contained in the fork's and never was the fork's, otherwise ``None``."""
        git = restacking.git
        local = git.local_commit(branch=restacking.branch.name)
        published = restacking.published_commit
        if (
            local is None
            or git.contains(candidate=local, descendant=published)
            or git.has_been_at(reference=restacking.branch_reference, commit=local)
        ):
            return None
        return restacking.concluded(
            outcome=RestackOutcome.UNPUBLISHED_LOCAL_COMMITS,
            explanation=f"this checkout holds commits on it the fork lacks (at {local})"
            "; publish or discard them, then run the pass again",
        )


@dataclass(frozen=True, kw_only=True)
class RefuseWithoutTheSharedHistory(RestackStep):
    """
    Leaves a branch alone where this clone does not hold the history telling the parent's
    commits from the branch's own: restacked without it, a branch may bring back what the
    parent has since deleted.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: A failure outcome saying how to get the missing history, ``None`` when
            none is missing or git itself refuses the merge without a common commit."""
        git = restacking.git
        parent = restacking.parent_reference
        published = restacking.published_commit
        remote = restacking.configuration.fork_remote
        rebases = restacking.strategy is IntegrationStrategy.REBASE
        # A rebase replays each commit the clone does not see in the parent.
        lacks_history = (
            bool(git.cut_off_commits(parent, published))
            if rebases
            else git.may_miss_a_common_commit(first=parent, second=published)
        )
        if lacks_history:
            return restacking.concluded(
                outcome=RestackOutcome.INTEGRATION_FAILED,
                explanation="this clone holds only the latest part of the history, too "
                f"little to tell what '{restacking.parent}' already has; get the rest "
                f"with 'git fetch --unshallow {remote}', then run the pass again - if it "
                f"says the same, '{remote}' lacks that history too",
            )
        if rebases and not git.share_history(first=parent, second=published):
            return restacking.concluded(
                outcome=RestackOutcome.INTEGRATION_FAILED,
                explanation=f"it and '{restacking.parent}' share no commit",
            )
        return None


@dataclass(frozen=True, kw_only=True)
class IntegrateParent(RestackStep):
    """
    Integrates the parent's tip, answering a conflict through the branch's
    :class:`ConflictResponse`.

    A conflict is never resolved here - that is a change to somebody else's branch.

    A merge is made onto the deepest commit beneath the branch's
    :class:`SupersededMerges` it succeeds on, so the branch carries as few merges of its
    parent as merge cleanly however many passes it waits through. When every such merge
    fails, the parent is merged onto the published tip instead, so replacing earlier
    merges never turns a clean restack into a reported conflict.

    Unmerged paths are what make a failed integration a conflict, not its exit status:
    a merge also refuses when an untracked file is in the way, when the histories are
    unrelated, or when a reference does not resolve. Labelling those would name a
    branch that merges perfectly well, and the branch's owner would have nothing to
    fix - so they are reported as a plain failure of the pass instead.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: A conflict outcome when the parent left unmerged paths, a failure
            outcome when the integration failed without any, otherwise ``None``."""
        git = restacking.git
        integration = self._integrate(restacking=restacking)
        if integration.succeeded:
            return None
        conflicting = git.unmerged_paths()
        git.abandon(strategy=restacking.strategy)
        if not conflicting:
            return restacking.concluded(
                outcome=RestackOutcome.INTEGRATION_FAILED,
                explanation=integration.error_output,
            )
        return restacking.conflict_response.answer(
            restacking=restacking, conflicting_paths=conflicting
        )

    @classmethod
    def _integrate(cls, *, restacking: BranchUnderRestack) -> GitCommandResult:
        """
        :param restacking: The branch being restacked.
        :return: The integration that stands - the deepest merge replacing superseded
            merges that succeeded, otherwise the one onto the published tip.
        """
        tip = restacking.published_commit
        if restacking.strategy is IntegrationStrategy.REBASE:
            return cls._integrate_onto(restacking=restacking, start_point=tip)
        superseded = SupersededMerges(
            git=restacking.git, parent_reference=restacking.parent_reference
        )
        for start_point in superseded.replacement_start_points(tip=tip):
            if restacking.git.may_miss_a_common_commit(
                first=restacking.parent_reference, second=start_point
            ):
                continue
            replacing = cls._integrate_onto(
                restacking=restacking, start_point=start_point
            )
            if replacing.succeeded:
                return replacing
            restacking.git.abandon(strategy=restacking.strategy)
        return cls._integrate_onto(restacking=restacking, start_point=tip)

    @staticmethod
    def _integrate_onto(
        *, restacking: BranchUnderRestack, start_point: GitCommit
    ) -> GitCommandResult:
        """
        :param restacking: The branch being restacked.
        :param start_point: The commit to check out before integrating.
        :return: The finished integration of the parent's tip.
        """
        git = restacking.git
        git.check_out_detached(revision=start_point)
        if restacking.strategy is IntegrationStrategy.REBASE:
            return git.rebase(revision=restacking.parent_reference)
        return git.merge(
            revision=restacking.parent_reference, message=restacking.merge_message
        )


@dataclass(frozen=True, kw_only=True)
class RefuseAnUnsafeMove(RestackStep):
    """
    Puts the push through the checks before it is made, without exception.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome | None:
        """:param restacking: The branch being restacked.
        :return: A refused outcome carrying every reason, otherwise ``None``."""
        refusals = tuple(
            refusal.reason
            for refusal in restacking.checks.refusals(
                move=ProposedCommitMove(
                    action=CommitMoveAction.RESTACK,
                    source=restacking.branch.name,
                    destination=restacking.branch.name,
                    destination_remote=restacking.configuration.fork_remote,
                    detached_commit=restacking.git.commit_at(
                        revision=UnresolvedRevision.head
                    ),
                )
            )
        )
        if refusals:
            return restacking.concluded(
                outcome=RestackOutcome.REFUSED, refusals=refusals
            )
        return None


@dataclass(frozen=True, kw_only=True)
class PublishBranch(RestackStep):
    """
    Publishes the integrated branch, reporting rather than forcing a rejection.

    A merge that no longer contains the published tip replaced superseded merges, which
    is the one rewrite a merge publishes - under a lease, like a rebase.
    """

    def attempt(self, *, restacking: BranchUnderRestack) -> BranchOutcome:
        """:param restacking: The branch being restacked.
        :return: What became of the push - this step always concludes the branch."""
        git = restacking.git
        push = git.push(
            proposed=ProposedPush.publishing(
                remote=restacking.configuration.fork_remote,
                branch=restacking.branch.name,
                strategy=restacking.strategy,
                replaces_superseded_merges=not git.contains(
                    candidate=restacking.published_commit,
                    descendant=UnresolvedRevision.head,
                ),
                published_commit=restacking.published_commit,
            )
        )
        if not push.succeeded:
            return restacking.concluded(
                outcome=RestackOutcome.PUSH_REJECTED, explanation=push.error_output
            )
        git.fetch_tracked_branches(
            restacking.branch.name, remote=restacking.configuration.fork_remote
        )
        return restacking.concluded(
            outcome=RestackOutcome.PUSHED,
            pushed_commit=git.commit_at(revision=UnresolvedRevision.head),
        )
