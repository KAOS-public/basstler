"""
Fill in what each item of a plan shows on its page, from live pull request data.
"""

from __future__ import annotations

from basstler.github.pull_request_ends import PullRequestText
from dataclasses import dataclass, field

from basstler.git.branch import Branch
from basstler.github.exceptions import GitHubRateLimitReached, GitHubRequestFailed
from basstler.github.pull_request_state import (
    ForkLineage,
    LivePullRequests,
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import Repository
from basstler.github.stack_configuration import (
    CommittedStackConfiguration,
    StackSetting,
)
from basstler.maintenance.promotion import PromotionSummary
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.model import ItemStatus
from basstler.plan.structure import Item, Plan
from basstler.plan_site.published_plan_pages import HasPublishedPlanPages
from basstler.plan_site.cards import (
    DependencyChip,
    PlanItemAction,
    ItemCard,
    PromotionButton,
    ResolveAction,
    ResolveLabel,
    StartNowAction,
)
from basstler.plan_site.unnamed_repositories import HasUnnamedRepositories
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.stack.branch_status import BranchStatus
from basstler.stack.promotability import PromotionReadiness
from basstler.stack.promotion_link import PromotionLink, PromotionTarget

# %% the classifier


@dataclass(kw_only=True)
class ItemClassifier(HasPublishedPlanPages, HasUnnamedRepositories):
    """
    Fills in every item's live state, pull request and drift, shows an item whose pull
    request merged as done, and builds each item's card.
    """

    plan: Plan
    """
    The plan whose items are classified.
    """

    live_pull_requests: LivePullRequests
    """
    What was read of every repository the plan's items name.
    """

    dependencies: DependencyResolver
    """
    The resolver of the plan's dependencies.
    """

    needs_resolution_label: str = field(
        default_factory=lambda: CommittedStackConfiguration().values()[
            StackSetting.NEEDS_RESOLUTION_LABEL
        ]
    )
    """
    The pull request label withholding a branch from promotion.
    """

    def classify(self) -> dict[str, ItemCard]:
        """
        Fill in every item of :attr:`plan` in place.

        :return: Each item's card, by item id.
        """
        self.dependencies.classify_live_states(
            live_pull_requests=self.live_pull_requests
        )
        for item in self.plan.items:
            self._classify_pull_request(item=item)
        cards = {}
        for item in self.plan.items:
            card = ItemCard(
                item=item,
                dependency_chips=[
                    DependencyChip.from_dependency(
                        dependency=dependency,
                        published_plan_pages=self.published_plan_pages,
                    )
                    for dependency in self.dependencies.dependencies_of(item=item)
                ],
                action=self._action_for(item=item),
                promotion=self._promotion_for(item=item),
                set_aside=self.plan.set_aside_of(item=item),
            )
            card.pending_start_action = self._pending_start_action_for(card=card)
            cards[item.identifier] = card
        return cards

    def _classify_pull_request(self, *, item: Item) -> None:
        """
        Fill in what one item's own pull request decides about it.
        """
        if item.live_state is LiveState.MERGED:
            item.status = ItemStatus.DONE
        if item.pull_request_record is not None:
            item.upstream_pull_request_url = item.pull_request_record.upstream_link
            item.pull_request_record.is_listed_upstream = self._is_listed_upstream(
                item=item
            )
            item.pull_request_record.is_promotable = self._is_promotable(item=item)
        item.drift_description = (
            None
            if self.plan.handover_record is not None
            else self._drift_description_of(item=item)
        )
        item.access_warning = self._access_warning_for(item=item)
        item.needs_review = (
            item.live_state is LiveState.OPEN_DRAFT
            and self.plan.set_aside_of(item=item) is None
        )

    def _access_warning_for(self, *, item: Item) -> str | None:
        """
        :return: What the item shows when its repository was not read, without the name
            of one that may not be named; ``None`` when it was read.
        """
        if item.live_state not in {
            LiveState.REPOSITORY_UNREADABLE,
            LiveState.NOT_CHECKED,
        }:
            return None
        repository = self.plan.repository_of(item=item)
        if self.unnamed_repositories.withhold(named=(repository,)):
            return (
                "this item shows no live state: the build cannot read its repository, "
                "which is not known to be public"
            )
        return self.access_warning_of(
            repository=repository,
            refusal=self.live_pull_requests.read_failures[repository],
        )

    def _is_promotable(self, *, item: Item) -> bool:
        """
        :return: :attr:`PullRequestRecord.is_promotable` of the item's pull request.
        """
        lineage = self._lineage_to_promote_to(item=item)
        return lineage is not None and not (
            self._readiness_of(
                item=item, record=item.pull_request_record, lineage=lineage
            ).blockers
        )

    def _lineage_to_promote_to(self, *, item: Item) -> ForkLineage | None:
        """
        :return: What the item's open pull request's fork was forked from, ``None`` when
            it is not open in a fork, its plan was handed over, or either repository may
            not be named.
        """
        if self.plan.handover_record is not None or not item.has_open_pull_request:
            return None
        fork = self.plan.repository_of(item=item)
        lineage = self.live_pull_requests.fork_lineages.get(fork)
        if lineage is None or self.unnamed_repositories.include_any_of(
            repositories=(fork, lineage.upstream_repository)
        ):
            return None
        return lineage

    def _is_listed_upstream(self, *, item: Item) -> bool | None:
        """
        :return: :attr:`PullRequestRecord.is_listed_upstream` of the item's pull
            request.
        """
        repository = self.plan.repository_of(item=item)
        if repository in self.live_pull_requests.forks_with_unread_upstream:
            return None
        return item.branch in self.live_pull_requests.upstream_pull_requests.get(
            repository, {}
        )

    def _promotion_for(self, *, item: Item) -> PromotionButton | None:
        """
        :return: The button promoting the item's open pull request to the upstream of
            the fork it is in, ``None`` when there is none to promote it to.
        """
        lineage = self._lineage_to_promote_to(item=item)
        record = item.pull_request_record
        if lineage is None or record is None:
            return None
        fork = self.plan.repository_of(item=item)
        blockers = self._readiness_of(
            item=item, record=record, lineage=lineage
        ).blockers
        link = PromotionLink.from_target(
            target=PromotionTarget(
                upstream_base=Branch(
                    repository=lineage.upstream_repository,
                    name=lineage.upstream_default_branch,
                ),
                fork=fork,
            ),
            branch=item.branch,
            text=PullRequestText(
                title=record.title or item.title,
                body=PromotionSummary().upstream_description(
                    fork_pull_request_url=fork.pull_request_url(
                        number=item.pull_request_number
                    )
                ),
            ),
        )
        return PromotionButton(
            upstream_repository=lineage.upstream_repository,
            form_url=link.url,
            blockers=tuple(blockers),
        )

    def _readiness_of(
        self, *, item: Item, record: PullRequestRecord, lineage: ForkLineage
    ) -> PromotionReadiness:
        """
        :return: What decides whether the item's pull request may be promoted.
        """
        return PromotionReadiness(
            status=BranchStatus.derive(
                draft=record.draft,
                merged=record.was_merged,
                in_review=record.is_under_review_upstream is True,
            ),
            parent_landed=self._base_has_landed(
                item=item, record=record, lineage=lineage
            ),
            withheld=record.conflicts_with_base(
                needs_resolution_label=self.needs_resolution_label
            ),
            checks_failed=record.check_state is not None and record.check_state.failed,
        )

    def _base_has_landed(
        self, *, item: Item, record: PullRequestRecord, lineage: ForkLineage
    ) -> bool:
        """
        :return: Whether the branch the item's pull request is stacked on is a default
            branch, or the branch of a plan item that has merged in the same repository
            or in the upstream it contributes to.
        """
        repositories = (self.plan.repository_of(item=item), lineage.upstream_repository)
        return record.base in (
            lineage.fork_default_branch,
            lineage.upstream_default_branch,
        ) or any(
            candidate.branch == record.base
            and candidate.live_state is LiveState.MERGED
            and self.plan.repository_of(item=candidate) in repositories
            for candidate in self.plan.items
        )

    def _action_for(self, *, item: Item) -> PlanItemAction | None:
        """
        One item's action button: none for an item of a plan handed over, whose receiver
        acts on it, for a done item, or for an item free to start until its dependencies
        are ready to build on.
        """
        if self.plan.handover_record is not None:
            return None
        match item.status:
            case ItemStatus.DONE:
                return None
            case ItemStatus.NOT_STARTED if item.is_free_to_start:
                if not self.dependencies.dependencies_are_ready(item=item):
                    return None
                return self._start_action_for(item=item)
            case ItemStatus.NOT_STARTED | ItemStatus.BLOCKED:
                label = ResolveLabel.RESOLVE
            case ItemStatus.IN_PROGRESS:
                label = ResolveLabel.RESUME
            case ItemStatus.DEFERRED:
                label = ResolveLabel.RECONSIDER
        return ResolveAction(
            label=label,
            plan_id=self.plan.id,
            item_identifier=item.identifier,
            difficulty=item.difficulty,
        )

    def _start_action_for(self, *, item: Item) -> StartNowAction:
        """
        Build the action that starts one not-started item.
        """
        return StartNowAction(
            plan_id=self.plan.id,
            item_identifier=item.identifier,
            difficulty=item.difficulty,
        )

    def _pending_start_action_for(self, *, card: ItemCard) -> StartNowAction | None:
        """
        Build the start action of a not-started item that only open draft dependencies
        hold back, or ``None`` for any other item and for every item set aside.

        Reads :attr:`ItemCard.action` and :attr:`ItemCard.dependency_chips`.
        """
        if card.set_aside is not None:
            return None
        if card.item.status is not ItemStatus.NOT_STARTED or card.action is not None:
            return None
        if not all(
            chip.dependency.is_ready_to_unblock_dependents()
            or chip.draft_pull_request is not None
            for chip in card.dependency_chips
        ):
            return None
        return self._start_action_for(item=card.item)

    @staticmethod
    def access_warning_of(
        *, repository: Repository, refusal: GitHubRequestFailed
    ) -> str:
        """
        :param repository: The repository that was not read.
        :param refusal: GitHub's refusal of its read.
        :return: What an item on it shows: that its live state is missing, why, and how
            to grant the build's read token access, or when to build again.
        """
        if isinstance(refusal, GitHubRateLimitReached):
            return (
                "this item shows no live state: "
                f"{refusal.describe_unread_repository(repository=repository)}"
            )
        return (
            f"the build cannot read {repository}, so this item shows no live state: "
            f"{refusal.error_message()}; {PlanSiteSecret.private_repository_correction}"
        )

    @staticmethod
    def _drift_description_of(*, item: Item) -> str | None:
        """
        Why one item's status disagrees with its live state, or ``None`` if it agrees.
        """
        match item.live_state, item.status:
            case LiveState.NOT_FOUND, _:
                return f"pull request #{item.pull_request_number} not found on GitHub"
            case ((LiveState.OPEN_DRAFT | LiveState.OPEN_READY), ItemStatus.DONE):
                return f"marked done, but pull request #{item.pull_request_number} is still open"
            case (
                (LiveState.OPEN_DRAFT | LiveState.OPEN_READY),
                ItemStatus.NOT_STARTED,
            ):
                return f"marked not started, but pull request #{item.pull_request_number} is open"
            case LiveState.CLOSED_UNMERGED, (
                ItemStatus.IN_PROGRESS | ItemStatus.BLOCKED
            ):
                return f"marked {item.status.value}, but pull request #{item.pull_request_number} is closed unmerged"
            case LiveState.CLOSED_UNMERGED, ItemStatus.DONE:
                return f"marked done, but pull request #{item.pull_request_number} was closed without merging"
            case _:
                return None
