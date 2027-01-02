"""
Continuing a handover's underway items on the receiver's own repository: each item whose
pull request has not merged has its branch, and the branch it stacks on, pushed there,
and its pull request opened again from them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandRunner
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch
from basstler.git_subcommand import RemoteSubcommand
from basstler.github.client import GitHubClient
from basstler.github.issue import Issue
from basstler.github.post import GitHubPost, PostSection
from basstler.github.pull_request import NewPullRequest
from basstler.github.repository import PullRequestReference, Repository
from basstler.github.repository_access import PullRequestListState
from basstler.plan.handover import PlanHandover
from basstler.plan.handover_originals import OriginalPullRequest
from basstler.render_common import TemplatePage
from basstler.plan.locations import PlanHandoverLocation
from basstler.git_option import GitOption

# %% what was continued


@dataclass(frozen=True, kw_only=True)
class ItemContinuation:
    """
    An underway item's pull request, opened again on the receiver's repository.
    """

    original: OriginalPullRequest
    """
    The pull request it was started in, which keeps its review threads.
    """

    continued: PullRequestReference
    """
    The pull request on the receiver's repository the item now names.
    """


@dataclass(frozen=True, kw_only=True)
class ContinuedHandover:
    """
    A handover whose underway items name the pull requests continuing them.
    """

    handover: PlanHandover
    """
    The handover, every plan on the receiver's repository.
    """

    continuations: tuple[ItemContinuation, ...]
    """
    Every item continued, in plan and item order.
    """


# %% continuing them


@dataclass(frozen=True, kw_only=True)
class UnderwayWork:
    """
    Continues the underway items of handed-over plans on the receiver's repository.

    An item is continued when it names a branch and a pull request not merged on another
    repository. Running it again reuses the branches and pull requests already
    continued.
    """

    git: GitCommandRunner
    """
    The receiver's checkout.
    """

    client: GitHubClient
    """
    Reads the original pull requests and opens the receiver's.
    """

    remote: str = "origin"
    """
    The receiver's remote naming their repository.
    """

    @property
    def repository(self) -> Repository:
        """
        The receiver's repository.
        """
        return Repository.from_configured_remote(git=self.git, remote=self.remote)

    def continue_underway_items(self, *, handover: PlanHandover) -> ContinuedHandover:
        """
        :param handover: The handover taken over.
        :return: It with every plan moved onto the receiver's repository and every
            continued item naming its new pull request.
        """
        repository = self.repository
        continuations = tuple(
            self.reopen_on_receiver(original=original)
            for original in OriginalPullRequest.read_every_unmerged(
                handover=handover, receiver_repository=repository, client=self.client
            )
        )
        return ContinuedHandover(
            handover=PlanHandover(
                plans=tuple(
                    plan.moved_to_repository(
                        repository=repository
                    ).record_pull_requests(
                        numbers={
                            continuation.original.item.item_identifier: (
                                continuation.continued.number
                            )
                            for continuation in continuations
                            if continuation.original.item.plan_id == plan.identifier
                        }
                    )
                    for plan in handover.plans
                ),
                progress_notes=handover.progress_notes,
                repository_rules=handover.repository_rules,
            ),
            continuations=continuations,
        )

    def reopen_on_receiver(self, *, original: OriginalPullRequest) -> ItemContinuation:
        """
        Copy the original's branch, and the branch it merges into where the receiver's
        repository has none, to the receiver's repository, and open the pull request
        there as a draft unless one is open already.

        :param original: An unmerged pull request on another repository.
        :raises GitCommandFailed: If either repository cannot be read, or the receiver's
            has the original's branch at a commit the copy does not descend from.
        :return: The continuation.
        """
        repository = self.repository
        head = Branch(repository=repository, name=original.summary.head.name)
        base = Branch(repository=repository, name=original.summary.base.name)
        self.copy_branch_to_receiver(
            branch=Branch(repository=original.repository, name=head.name),
            replace=True,
        )
        self.copy_branch_to_receiver(
            branch=Branch(repository=original.repository, name=base.name),
            replace=False,
        )
        opening = NewPullRequest(
            branches=BaseAndHead(base=base, head=head),
            title=original.summary.title,
            body=(
                f"Continues {original.url}, handed over with basstler; its review "
                "threads and checks stay there."
            ),
        )
        already_open = self.client.get_entries(
            path=PullRequestListState.OPEN.path_between(ends=opening)
        )
        opened = Issue.from_json(
            data=already_open[0] if already_open else self.client.send(write=opening)
        )
        return ItemContinuation(
            original=original,
            continued=PullRequestReference(repository=repository, number=opened.number),
        )

    def copy_branch_to_receiver(
        self, *, branch: Branch[Repository], replace: bool
    ) -> None:
        """
        Push *branch* to the receiver's repository under the same name.

        :param branch: A branch of another repository.
        :param replace: Whether to push it where the receiver's repository has it
            already; it is pushed without force either way, so a branch that moved
            elsewhere there is never overwritten.
        :raises GitCommandFailed: If either repository cannot be read, *branch* is gone
            from its own, or the receiver's is at a commit it does not descend from.
        """
        if (
            not replace
            and RemoteBranch(
                repository=Remote(git=self.git, location=self.remote), name=branch.name
            )
            .listing_attempt()
            .raise_if_failed()
            .output
        ):
            return
        fetched = RemoteBranch(
            repository=Remote(git=self.git, location=branch.repository.clone_url),
            name=branch.name,
        )
        fetched.fetch_listed()
        self.git.run(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            GitOption.END_OF_OPTIONS,
            self.remote,
            f"{fetched.local_reference}:{branch.reference}",
        )


# %% importing


@dataclass(frozen=True, kw_only=True)
class HandoverImport:
    """
    Saves a handover onto the receiver's notes branch, first continuing its underway
    items on the receiver's repository unless told not to.
    """

    project_root: Path
    """
    The receiver's checkout, whose notes branch receives the handover.
    """

    client: GitHubClient
    """
    Reads and writes the sender's and the receiver's pull requests.
    """

    continues_underway_work: bool = True
    """
    Whether underway items of plans on another repository are continued on the
    receiver's, rather than left naming the sender's pull requests.
    """

    def save(self, *, handover: PlanHandover) -> ContinuedHandover:
        """
        :param handover: The handover taken over.
        :raises PlanAlreadyTrackedError: If the notes branch already holds one of its
            plans.
        :return: The handover as saved, with the items continued.
        """
        continued = (
            UnderwayWork(
                git=GitCommandRunner(working_directory=self.project_root),
                client=self.client,
            ).continue_underway_items(handover=handover)
            if self.continues_underway_work
            else ContinuedHandover(handover=handover, continuations=())
        )
        continued.handover.save_to_notes_branch(project_root=self.project_root)
        return continued


class TakenOverPost(GitHubPost):
    """
    The comment a handover pull request is closed with once it is taken over.
    """

    taken_over: Annotated[str, PostSection(label="Taken over")]
    """
    The notes branch the handover was saved onto.
    """

    continued_items: Annotated[str | None, PostSection(label="Continued items")] = None
    """
    The pull requests the underway items continue in, as a table; ``None`` when no item
    was underway.
    """

    @classmethod
    def from_handover(
        cls, *, continued: ContinuedHandover, notes_branch: str
    ) -> TakenOverPost:
        """
        :param continued: The handover as taken over.
        :param notes_branch: The notes branch it was saved onto.
        :return: The comment telling what the import did.
        """
        taken_over = (
            f"Taken over onto `{notes_branch}` with `basstler plan-handover import`."
        )
        if not continued.continuations:
            return cls(taken_over=taken_over)
        return cls(
            taken_over=taken_over,
            continued_items=TemplatePage.render_named_template(
                template_name=PlanHandoverLocation.TAKEN_OVER_TEMPLATE.name,
                continued=continued,
            ).strip(),
        )
