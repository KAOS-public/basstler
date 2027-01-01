"""
The look at every plan, its history, the merged code and the pull requests, written down
as the observations a day's list is made from.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Set
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import cached_property
from itertools import chain
from pathlib import Path

from basstler.git.commit import GitCommit
from basstler.github.account import GitHubAccount
from basstler.github.issue import DatedIssue
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.pull_request_state import LivePullRequests, PullRequestRecord
from basstler.github.constants import MergeableState
from basstler.recommender.seen_pull_request import OwnerTurn, SeenPullRequest
from basstler.github.rest_models import WrittenReviewComment
from basstler.github.repository import (
    IssueReference,
    PullRequestReference,
    Repository,
)
from basstler.recommender.owner_identity import MergeCredit, OwnerIdentity
from basstler.plan.dependencies import (
    DependencyReference,
    ItemReference,
    PlanReference,
)
from basstler.plan.exceptions import MissingPlanDirectory
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.structure import Item, Plan
from basstler.plan.validation import PlanValidator
from basstler.plan_site.build_progress import ProgressTeller
from basstler.plan_site.exceptions import RegistryFileMissing, RegistryUnreadableError
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.locations import PrivateFolderLocation, SiteProjectLocation
from basstler.plan_site.work_observation.fetched_repository import FetchedRepository
from basstler.plan_site.work_observation.landed_work import (
    BranchWork,
    Landing,
    LandingMap,
)
from basstler.plan_site.work_observation.listed_review import (
    ConversationTurn,
    ListedReview,
    ReviewConversations,
    SubmittedReviews,
)
from basstler.plan_site.work_observation.plan_past import (
    BEGUN_STATUSES,
    ItemPast,
    NotesHistory,
    PlansPast,
    PlanVersion,
)
from basstler.plan_site.work_observation.typed_comment import TypedCommentRule
from basstler.plan_site.work_observation.work_sentences import WorkSentence
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedSource,
    ObservedWork,
    PaperDay,
    RepositoryListing,
    SentReview,
)
from basstler.recommender.owner_settings import OwnerSettings
from basstler.recommender.priority_issue import PriorityIssue
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.shown_days import ShownDays
from basstler.recommender.work_reference import WorkReference
from basstler.recommender.work_task import TaskKind
from basstler.shell_configuration import PersonalNotesSetting
from basstler.simultaneous_calls import SimultaneousCalls
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which warns of a plan that is left out.
"""

# %% the sources


@dataclass(kw_only=True)
class SourceLook:
    """
    The sources of one look, each fetched once, with how reading it went.
    """

    folder: Path
    """
    The folder holding the copies of the repositories.
    """

    remote_root: str
    """
    Where repositories are fetched from.
    """

    made_at: datetime
    """
    When the look is.
    """

    previous: Observations
    """
    What the look before saw.
    """

    progress: ProgressTeller = field(default_factory=ProgressTeller)
    """
    What tells how many repositories and pull requests were looked at.
    """

    simultaneous_calls: SimultaneousCalls = field(default_factory=SimultaneousCalls)
    """
    How what waits for an answer is asked side by side.
    """

    source_by_name: dict[str, ObservedSource] = field(default_factory=dict)
    """
    How reading each source went so far.
    """

    copy_by_repository: dict[Repository, FetchedRepository | None] = field(
        default_factory=dict
    )
    """
    The copy of each repository looked at so far, ``None`` when there never was one.
    """

    def copies_of(
        self, *, repositories: Iterable[Repository]
    ) -> dict[Repository, FetchedRepository | None]:
        """
        :param repositories: Repositories, those not fetched yet fetched side by side.
        :return: The copy of each as fresh as it can be had: of an earlier look when the
            repository cannot be read now, ``None`` when it never could.
        """
        wanted = tuple(dict.fromkeys(repositories))
        unfetched = tuple(
            FetchedRepository.open_in(
                folder=self.folder, repository=repository, remote_root=self.remote_root
            )
            for repository in wanted
            if repository not in self.copy_by_repository
        )
        self.progress.expect(count=len(unfetched))
        fetches = self.simultaneous_calls.answers(
            call=FetchedRepository.fetch, items=unfetched
        )
        for copy, fetched in zip(unfetched, fetches, strict=True):
            self.record(
                name=copy.repository.full_name,
                problem=(
                    None
                    if fetched.succeeded
                    else " ".join(fetched.error_output.split())
                ),
            )
            self.copy_by_repository[copy.repository] = (
                copy if fetched.succeeded or copy.was_ever_fetched else None
            )
            self.progress.advance()
        return {
            repository: self.copy_by_repository[repository] for repository in wanted
        }

    def record(self, *, name: str, problem: str | None) -> None:
        """
        :param name: A source.
        :param problem: Why it could not be read, ``None`` when it was.
        """
        before = self.previous.source_by_name.get(name.casefold())
        read_at = self.made_at if problem is None else before and before.read_at
        self.source_by_name[name] = ObservedSource(
            name=name, read_at=read_at, problem=problem
        )

    def is_read_now(self, *, repository: Repository) -> bool:
        """
        :param repository: A repository.
        :return: Whether this look read it.
        """
        source = self.source_by_name.get(repository.full_name)
        return source is not None and source.problem is None

    def has_problem_with(self, *, names: Iterable[str]) -> bool:
        """
        :param names: Sources.
        :return: Whether any of them was asked and could not be read, so that a sign it
            would show may only be unseen.
        """
        return any(
            name in self.source_by_name
            and self.source_by_name[name].problem is not None
            for name in names
        )


# %% the plans' work


@dataclass(frozen=True, kw_only=True)
class PlannedPiece:
    """
    One item of a plan as it is now, with what the history says about it.
    """

    reference: ItemReference
    """
    The item, by the repository whose notes hold it.
    """

    plan: Plan
    """
    Its plan.
    """

    item: Item
    """
    The item.
    """

    sentences: tuple[WorkSentence, ...]
    """
    What its title and notes say.
    """

    @property
    def repository(self) -> Repository:
        """
        The repository its branch is in.
        """
        return self.plan.repository_of(item=self.item)

    @property
    def pull_request(self) -> PullRequestReference | None:
        """
        Its pull request, ``None`` before it has one.
        """
        number = self.item.pull_request_number
        if number is None:
            return None
        return PullRequestReference(repository=self.repository, number=number)


@dataclass(frozen=True, kw_only=True)
class StateGathering:
    """
    One look at everything, and what the look before saw where a source fails.
    """

    look: SourceLook
    """
    The sources.
    """

    registry: Repository
    """
    The repository whose notes hold the hub file.
    """

    landing_repositories: tuple[Repository, ...]
    """
    The repositories the work of others ends up in, such as a fork's upstream.
    """

    pull_requests: PullRequestSource
    """
    Reads the pull requests.
    """

    owner: OwnerIdentity
    """
    Whose commits make a merged pull request count, and where their papers are.
    """

    skipped_plan_commits: frozenset[GitCommit] = frozenset()
    """
    The commits whose saved plans are left out.
    """

    shown: ShownDays = ShownDays()
    """
    The owner's lists so far.
    """

    priority_issue_authors: tuple[GitHubAccount, ...] = ()
    """
    :attr:`OwnerSettings.priority_issue_authors`.
    """

    days_of_merges: int = 70
    """
    How many days back merged pull requests are looked at one by one, which has to cover
    the weeks the pace is read from.
    """

    days_of_reviews: int = 14
    """
    How many days back the owner's comments on pull requests are looked for, which has
    to cover the weeks a share is counted in.
    """

    @classmethod
    def open_in(
        cls,
        *,
        private_folder: Path,
        made_at: datetime,
        remote_root: str,
        registry: Repository,
        landing_repositories: tuple[Repository, ...],
        pull_requests: PullRequestSource,
        owner: OwnerIdentity,
        previous: Observations,
        skipped_plan_commits: frozenset[GitCommit] = frozenset(),
        progress: ProgressTeller | None = None,
    ) -> StateGathering:
        """
        :param private_folder: The owner's private folder.
        :param made_at: When the look is.
        :param remote_root: Where repositories are fetched from.
        :param registry: See :attr:`registry`.
        :param landing_repositories: See :attr:`landing_repositories`.
        :param pull_requests: See :attr:`pull_requests`.
        :param owner: See :attr:`owner`.
        :param previous: What the look before saw.
        :param skipped_plan_commits: See :attr:`skipped_plan_commits`.
        :param progress: See :attr:`SourceLook.progress`, ``None`` to tell nobody.
        :return: The look, not taken yet.
        """
        return cls(
            look=SourceLook(
                folder=private_folder / PrivateFolderLocation.FETCHED_REPOSITORIES,
                remote_root=remote_root,
                made_at=made_at,
                previous=previous,
                progress=progress or ProgressTeller(),
            ),
            registry=registry,
            landing_repositories=landing_repositories,
            pull_requests=pull_requests,
            owner=owner,
            skipped_plan_commits=skipped_plan_commits,
            shown=ShownDays.read_from(folder=private_folder),
            priority_issue_authors=OwnerSettings.read_from(
                folder=private_folder
            ).priority_issue_authors,
        )

    def observations(self) -> Observations:
        """
        :raises RegistryUnreadableError: If the registry was never read.
        :raises RegistryFileMissing: If its notes hold no hub file.
        :return: What is seen now, and what was seen before of the plans that cannot be
            read now.
        """
        finished_earlier = (
            self._observed_finished(reference=reference, end=end)
            for reference, end in self._end_by_dropped.items()
        )
        seen = [
            self._with_earlier_signs(work=work)
            for work in self._with_changed_line_counts(
                works=chain(
                    (self._observed(piece=piece) for piece in self.pieces_looked_at),
                    finished_earlier,
                )
            )
        ]
        in_no_plan = self._with_changed_line_counts(works=self._merged_in_no_plan())
        closed_from_lists = tuple(
            self._closed_from_lists(seen_elsewhere={work.work for work in in_no_plan})
        )
        paper_days = tuple(self._paper_days())
        waiting = tuple(self._waiting_in_no_plan())
        priority_issues = tuple(self._priority_issues())
        sent_reviews = tuple(self._sent_reviews())
        previous = self.look.previous
        unread = (work for work in previous.works if self._is_unread(work=work))
        return Observations(
            made_at=self.look.made_at,
            sources=tuple(self.look.source_by_name.values()),
            works=(*seen, *in_no_plan, *closed_from_lists, *unread),
            paper_days=paper_days,
            sent_reviews=(
                *sent_reviews,
                *(
                    review
                    for review in previous.sent_reviews
                    if self._is_unread_repository(
                        repository=review.pull_request.repository
                    )
                ),
            ),
            waiting_pull_requests=(
                *waiting,
                *self._not_read_again(pull_requests=previous.waiting_pull_requests),
            ),
            merges_by_others=(
                *self._merges_by_others,
                *self._not_read_again(pull_requests=previous.merges_by_others),
            ),
            priority_issues=(
                *priority_issues,
                *(
                    issue
                    for issue in previous.priority_issues
                    if self.look.has_problem_with(
                        names=(
                            listing.source_name(repository=issue.work.repository)
                            for listing in RepositoryListing
                        )
                    )
                ),
            ),
        )

    def _is_unread_repository(self, *, repository: Repository) -> bool:
        """
        :param repository: A repository.
        :return: Whether its pull requests were asked for and could not be read.
        """
        return self.look.has_problem_with(
            names=(RepositoryListing.PULL_REQUESTS.source_name(repository=repository),)
        )

    def _not_read_again(
        self, *, pull_requests: Iterable[SeenPullRequest]
    ) -> Iterator[SeenPullRequest]:
        """
        :param pull_requests: Pull requests the look before saw.
        :return: Those whose repository could not be read now.
        """
        return (
            pull_request
            for pull_request in pull_requests
            if self._is_unread_repository(repository=pull_request.repository)
        )

    def _is_unread(self, *, work: ObservedWork) -> bool:
        """
        :param work: What the look before saw of a piece of work.
        :return: Whether what would show it could not be read now.
        """
        if isinstance(work.work, ItemReference):
            return self._plan_of(reference=work.work) not in self._read_plans
        return isinstance(work.work, IssueReference) and self._is_unread_repository(
            repository=work.work.repository
        )

    # %% the plans

    @cached_property
    def hub(self) -> PlanHub:
        """
        The registry's hub file.

        :raises RegistryUnreadableError: If the registry was never read.
        :raises RegistryFileMissing: If its notes hold no hub file.
        """
        notes_branch = PersonalNotesSetting.BRANCH.default
        copy = self.look.copies_of(repositories=(self.registry,))[self.registry]
        if copy is None:
            source = self.look.source_by_name[self.registry.full_name]
            raise RegistryUnreadableError.for_reason(
                reason=source.problem,
                registry=self.registry,
                notes_branch=notes_branch,
                private_repository_correction=PlanSiteSecret.private_repository_correction,
            )
        hub = PlanHub.from_yaml(
            text=copy.git.file_at(
                commit=notes_branch, path=SiteProjectLocation.PLAN_HUB
            )
        )
        if hub is None:
            raise RegistryFileMissing(
                registry=self.registry, path=SiteProjectLocation.PLAN_HUB
            )
        return hub

    @cached_property
    def notes_histories(self) -> tuple[NotesHistory, ...]:
        """
        The history of the plans of every listed repository that can be read.

        :raises yaml.YAMLError: If a saved plan that is not skipped is no YAML.
        """
        histories = []
        copies = self.look.copies_of(
            repositories=(*self.hub.listed_repositories, *self.landing_repositories)
        )
        for repository in self.hub.listed_repositories:
            copy = copies[repository]
            if copy is None:
                continue
            if copy.git.local_commit(branch=self.hub.notes_branch) is None:
                self.look.record(
                    name=repository.full_name,
                    problem=f"it has no branch {self.hub.notes_branch}",
                )
                continue
            histories.append(
                NotesHistory(
                    repository=repository,
                    git=copy.git,
                    branch_name=self.hub.notes_branch,
                    skipped_commits=self.skipped_plan_commits,
                )
            )
        for version in chain.from_iterable(
            history.skipped_versions for history in histories
        ):
            self.look.record(name=version.name, problem=version.reason)
        return tuple(histories)

    @cached_property
    def past(self) -> PlansPast:
        """
        What the history of every plan that can be read says.
        """
        return PlansPast.from_histories(histories=self.notes_histories)

    @cached_property
    def plan_by_reference(self) -> dict[PlanReference, Plan]:
        """
        Each plan as it is now; one that is not valid is warned about and left out.
        """
        plans: dict[PlanReference, Plan] = {}
        for reference, manifest in self.past.manifest_by_plan.items():
            if not manifest:
                continue
            # Only the plan itself is read, so what it depends on elsewhere is no matter.
            problems = [
                problem
                for problem in PlanValidator(manifest=manifest).problems
                if not isinstance(problem, MissingPlanDirectory)
            ]
            if problems:
                logger.warning(f"{reference.text} is not valid: {problems[0]}")
                continue
            plans[reference] = Plan.from_mapping(data=manifest)
        return plans

    @cached_property
    def _read_plans(self) -> frozenset[PlanReference]:
        """
        The plans whose items are known now, those that are gone included.
        """
        return frozenset(
            reference
            for reference, manifest in self.past.manifest_by_plan.items()
            if not manifest or reference in self.plan_by_reference
        )

    @staticmethod
    def _plan_of(*, reference: ItemReference) -> PlanReference:
        """
        :param reference: An item by its plan and the repository of its notes.
        :return: The plan.
        """
        return PlanReference(
            plan_id=reference.plan_id, notes_repository=reference.notes_repository
        )

    @cached_property
    def pieces(self) -> tuple[PlannedPiece, ...]:
        """
        Every item of every plan.
        """
        return tuple(
            PlannedPiece(
                reference=ItemReference(
                    notes_repository=reference.notes_repository,
                    plan_id=reference.plan_id,
                    item_identifier=item.identifier,
                ),
                plan=plan,
                item=item,
                sentences=tuple(
                    WorkSentence(
                        text=sentence, first_written=self.past.day_by_sentence[sentence]
                    )
                    for text in (item.title, item.notes or "")
                    for sentence in WorkSentence.split(text=text)
                ),
            )
            for reference, plan in self.plan_by_reference.items()
            for item in plan.items
        )

    @cached_property
    def _piece_by_reference(self) -> dict[ItemReference, PlannedPiece]:
        """
        Each of :attr:`pieces` by its item.
        """
        return {piece.reference: piece for piece in self.pieces}

    # %% what is looked at

    @cached_property
    def pieces_looked_at(self) -> tuple[PlannedPiece, ...]:
        """
        Those of :attr:`pieces` that are observed.
        """
        return self.pieces

    @cached_property
    def dropped_looked_at(self) -> tuple[ItemReference, ...]:
        """
        The items their plans hold no more that are observed.
        """
        return tuple(self._dropped_pull_requests)

    @property
    def repositories_looked_at(self) -> Iterable[Repository]:
        """
        The repositories whose issues and pull requests are asked for.
        """
        return (
            *self.hub.listed_repositories,
            *(piece.repository for piece in self.pieces),
            *(other.repository for other in self.owner.other_repositories),
        )

    def merges_looked_at(
        self, *, repository: Repository
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :param repository: A repository that can be read.
        :return: Its pull requests merged lately, of a plan or not.
        """
        return self.pull_requests.merged_since(
            repository=repository, moment=self._first_counted_merge
        )

    def waiting_looked_at(
        self, *, repository: Repository, owner: GitHubAccount
    ) -> dict[PullRequestReference, PullRequestRecord]:
        """
        :param repository: A repository that can be read.
        :param owner: The owner's account.
        :return: Its open pull requests that wait for them, of a plan or not.
        """
        return self.pull_requests.waiting_for(reviewer=owner, repository=repository)

    def issues_among(
        self, *, repository: Repository, awaited: Set[IssueReference]
    ) -> Iterator[DatedIssue]:
        """
        :param repository: A repository that can be read.
        :param awaited: Issues and pull requests, also of other repositories.
        :return: Those of the repository as GitHub has them now.
        """
        return (
            issue
            for issue in self.pull_requests.every_issue(repository=repository)
            if IssueReference(repository=repository, number=issue.number) in awaited
        )

    def candidates_for_priority(
        self, *, repository: Repository
    ) -> Iterable[DatedIssue]:
        """
        :param repository: A repository that can be read.
        :return: The issues of it that may go before all other work, as GitHub has them
            now.
        """
        return self.pull_requests.every_issue(repository=repository)

    def comments_looked_at(
        self, *, repository: Repository
    ) -> tuple[WrittenReviewComment, ...]:
        """
        :param repository: A repository that can be read.
        :return: The comments sent lately on lines of its pull requests, whoever sent
            them.
        """
        return self.pull_requests.review_comments_since(
            repository=repository,
            moment=self.look.made_at - timedelta(days=self.days_of_reviews),
        )

    # %% the code

    @cached_property
    def landing_map(self) -> LandingMap | None:
        """
        Where work ends up, ``None`` while one of :attr:`landing_repositories` was never
        read, since work would seem to end up in its fork then.
        """
        copies = self.look.copies_of(repositories=self.landing_repositories).values()
        if any(copy is None for copy in copies):
            return None
        return LandingMap(landings=tuple(Landing(copy=copy) for copy in copies))

    @cached_property
    def branch_work_by_repository(self) -> dict[Repository, BranchWork]:
        """
        The branches of every repository the work looked at is in that can be read.
        """
        if self.landing_map is None:
            return {}
        copies = self.look.copies_of(
            repositories=(piece.repository for piece in self.pieces_looked_at)
        )
        return {
            repository: self.landing_map.branch_work_of(copy=copy)
            for repository, copy in copies.items()
            if copy is not None
        }

    @cached_property
    def live_pull_requests(self) -> LivePullRequests:
        """
        The pull requests of the work looked at.
        """
        references = [
            reference
            for reference in (
                *(piece.pull_request for piece in self.pieces_looked_at),
                *(
                    self._dropped_pull_requests[reference]
                    for reference in self.dropped_looked_at
                ),
            )
            if reference is not None
            and reference.repository in self.branch_work_by_repository
            and self.look.is_read_now(repository=reference.repository)
        ]
        self._read_together(references=references)
        live = self.pull_requests.live_pull_requests_of(references=references)
        for repository in dict.fromkeys(
            (*live.pull_requests_by_repository, *live.read_failures)
        ):
            failure = live.read_failures.get(repository)
            self.look.record(
                name=RepositoryListing.PULL_REQUESTS.source_name(repository=repository),
                problem=None if failure is None else failure.error_message(),
            )
        return live

    def _read_together(self, *, references: Iterable[PullRequestReference]) -> None:
        """
        Read pull requests that are asked for next, and tell how far that is.

        :param references: The pull requests.
        """
        wanted = tuple(dict.fromkeys(references))
        self.look.progress.expect(count=len(wanted))
        for _ in self.pull_requests.read_together(references=wanted):
            self.look.progress.advance()

    @cached_property
    def replacement_by_pull_request(self) -> dict[PullRequestReference, str]:
        """
        What says that a pull request was replaced, by the pull request.
        """
        return {
            PullRequestReference(
                repository=piece.repository, number=number
            ): f"{piece.item.title} says: {sentence.text}"
            for piece in self.pieces
            for sentence in piece.sentences
            for number in sentence.replaced_pull_request_numbers
            if number != piece.item.pull_request_number
        }

    # %% one piece of work

    def _plan_today_of(self, *, reference: ItemReference) -> PlanVersion:
        """
        :param reference: An item a plan held once.
        :return: That plan as it is now.
        """
        return PlanVersion(
            manifest=self.past.manifest_by_plan[self._plan_of(reference=reference)]
        )

    @cached_property
    def _dropped_pull_requests(
        self,
    ) -> dict[ItemReference, PullRequestReference | None]:
        """
        The pull request of each item its plan holds no more, ``None`` without one.
        """
        return {
            reference: past.last_record.pull_request_in(
                plan_today=self._plan_today_of(reference=reference)
            )
            for reference, past in self.past.past_by_item.items()
            if reference not in self._piece_by_reference
        }

    @cached_property
    def _end_by_dropped(self) -> dict[ItemReference, ObservedEnd]:
        """
        What says that each item its plan finished and dropped is finished.
        """
        return {
            reference: end
            for reference in self.dropped_looked_at
            if (end := self._end_of_dropped(reference=reference)) is not None
        }

    def _end_of_dropped(self, *, reference: ItemReference) -> ObservedEnd | None:
        """
        :param reference: An item its plan holds no more.
        :return: That it was finished, by its pull request before its plan; ``None``
            when the pull request was not merged, or nothing says so.
        """
        pull_request = self._dropped_pull_requests[reference]
        record = self._record_of(reference=pull_request)
        if record is not None and not record.was_merged:
            return None
        if record is not None and record.merged_at is not None:
            return self._merged_end(
                reference=pull_request, merged_on=record.merged_at.date()
            )
        if self.past.past_by_item[reference].finished_on is None:
            return None
        return self._finished_end(reference=reference)

    @staticmethod
    def _merged_end(*, reference: PullRequestReference, merged_on: date) -> ObservedEnd:
        """
        :param reference: A merged pull request.
        :param merged_on: The day it was merged.
        :return: That its work is finished.
        """
        return ObservedEnd(
            state=SetAsideReason.FINISHED,
            certainty=ObservationCertainty.CERTAIN,
            proof_text=(
                f"Its pull request #{reference.number} was merged on {merged_on}."
            ),
            proof_url=reference.url,
            seen_at=merged_on,
        )

    @cached_property
    def _reference_by_pull_request(self) -> dict[PullRequestReference, ItemReference]:
        """
        The item each pull request a plan names or named belongs to.
        """
        named = (
            *self._dropped_pull_requests.items(),
            *((piece.reference, piece.pull_request) for piece in self.pieces),
        )
        return {
            pull_request: reference
            for reference, pull_request in named
            if pull_request is not None
        }

    @cached_property
    def _repositories_with_pull_requests(self) -> tuple[Repository, ...]:
        """
        The repositories whose pull requests are listed and can be read.
        """
        readable = []
        repositories = tuple(dict.fromkeys(self.repositories_looked_at))
        failures = self.look.simultaneous_calls.answers(
            call=lambda repository: self.pull_requests.read_failure_of(
                repository=repository
            ),
            items=repositories,
        )
        for repository, failure in zip(repositories, failures, strict=True):
            self.look.record(
                name=RepositoryListing.PULL_REQUESTS.source_name(repository=repository),
                problem=None if failure is None else failure.error_message(),
            )
            if failure is None:
                readable.append(repository)
        return tuple(readable)

    @cached_property
    def _merges_in_no_plan(self) -> tuple[SeenPullRequest, ...]:
        """
        Every pull request merged lately that no item of a plan ever named, none while
        nobody says who the owner is.
        """
        if not self.owner.is_known:
            return ()
        records = {
            reference: record
            for repository in self._repositories_with_pull_requests
            for reference, record in self.merges_looked_at(
                repository=repository
            ).items()
            if reference not in self._reference_by_pull_request
        }
        return tuple(self._seen_together(records=records).values())

    @property
    def _merges_by_others(self) -> Iterator[SeenPullRequest]:
        """
        Those of :attr:`_merges_in_no_plan` that are somebody else's work.
        """
        return (
            seen
            for seen in self._merges_in_no_plan
            if seen.merge_credit is MergeCredit.SOMEBODY_ELSE
        )

    def _merged_in_no_plan(self) -> Iterator[ObservedWork]:
        """
        :return: Those of :attr:`_merges_in_no_plan` that are the owner's, as work.
        """
        return (
            self._observed_merge(seen=seen)
            for seen in self._merges_in_no_plan
            if seen.merge_credit is not None and seen.merge_credit.is_counted
        )

    def _closed_from_lists(
        self, *, seen_elsewhere: Set[IssueReference]
    ) -> Iterator[ObservedWork]:
        """
        :param seen_elsewhere: The pull requests of no plan that are seen anyway.
        :return: Each issue and pull request of a list or shown beside one that was
            closed or merged lately and that no item of a plan names.
        """
        shown = {
            entry.work
            for entry in self.shown.entries
            if isinstance(entry.work, IssueReference)
        }
        awaited = (self.shown.listed_issues | shown) - seen_elsewhere
        listed = self._answer_by_repository(
            call=lambda repository: tuple(
                self.issues_among(repository=repository, awaited=awaited)
            ),
            repositories={work.repository for work in awaited},
        )
        for repository, issues in listed.items():
            for issue in issues:
                work = IssueReference(repository=repository, number=issue.number)
                reference = PullRequestReference(
                    repository=repository, number=issue.number
                )
                if (
                    reference not in self._reference_by_pull_request
                    and issue.closed_at is not None
                    and issue.closed_at >= self._first_counted_merge
                ):
                    yield self._observed_closed(work=work, issue=issue)

    def _observed_closed(
        self, *, work: IssueReference, issue: DatedIssue
    ) -> ObservedWork:
        """
        :param work: An issue or pull request of no plan.
        :param issue: The same as GitHub lists it, closed.
        :return: That it is over. It is no finished work of the owner's own, which would
            count towards their pace.
        """
        closed_on = issue.closed_at.date()
        return ObservedWork(
            work=work,
            title=issue.title,
            focus_area_name=self._usual_area_by_repository.get(work.repository),
            last_real_change=closed_on,
            end=ObservedEnd(
                state=(
                    SetAsideReason.SUPERSEDED
                    if issue.was_dropped
                    else SetAsideReason.DONE_ELSEWHERE
                ),
                certainty=ObservationCertainty.CERTAIN,
                proof_text=f"#{issue.number} was closed on {closed_on}.",
                proof_url=issue.url,
                seen_at=closed_on,
            ),
        )

    @cached_property
    def _owner_account(self) -> GitHubAccount | None:
        """
        The owner's account, ``None`` when nothing says.
        """
        return self.pull_requests.account()

    def _priority_issues(self) -> Iterator[PriorityIssue]:
        """
        :return: Each open issue of :attr:`priority_issue_authors` that is assigned to
            nobody or to the owner; a repository that refuses its issues is recorded.
        """
        if not self.priority_issue_authors:
            return
        candidates = self._answer_by_repository(
            call=lambda repository: tuple(
                self.candidates_for_priority(repository=repository)
            )
        )
        for repository, issues in candidates.items():
            for issue in issues:
                if (
                    issue.closed_at is None
                    and issue.listed_pull_request is None
                    and not issue.is_assigned_only_to_others(
                        account=self._owner_account
                    )
                    and any(
                        issue.author.is_same_account(other=account)
                        for account in self.priority_issue_authors
                    )
                ):
                    yield PriorityIssue(
                        work=IssueReference(repository=repository, number=issue.number),
                        title=issue.title,
                        author=issue.author,
                        opened_at=issue.opened_at,
                        focus_area_name=self._usual_area_by_repository.get(repository),
                    )
            refusal = self.pull_requests.issue_refusal_of(repository=repository)
            self.look.record(
                name=RepositoryListing.ISSUES.source_name(repository=repository),
                problem=None if refusal is None else refusal.error_message(),
            )

    def _waiting_in_no_plan(self) -> Iterable[SeenPullRequest]:
        """
        :return: Every open pull request that waits for the owner and that no item of a
            plan names.
        """
        if self._owner_account is None:
            return ()
        records = {
            reference: record
            for repository in self._repositories_with_pull_requests
            for reference, record in self.waiting_looked_at(
                repository=repository, owner=self._owner_account
            ).items()
            if reference not in self._reference_by_pull_request
        }
        return self._seen_together(records=records).values()

    def _answer_by_repository[Answer](
        self,
        *,
        call: Callable[[Repository], Answer],
        repositories: Set[Repository] | None = None,
    ) -> dict[Repository, Answer]:
        """
        :param call: What is asked of a repository, several of them at once.
        :param repositories: The only ones it is asked of, ``None`` for every one.
        :return: The answer of each of :attr:`_repositories_with_pull_requests`.
        """
        asked = tuple(
            repository
            for repository in self._repositories_with_pull_requests
            if repositories is None or repository in repositories
        )
        answers = self.look.simultaneous_calls.answers(call=call, items=asked)
        return dict(zip(asked, answers, strict=True))

    @cached_property
    def _listed_reviews(self) -> dict[PullRequestReference, ListedReview]:
        """
        What the owner sent on each pull request a list asked them to review: on every
        open one, and on one merged only for :attr:`days_of_reviews`.
        """
        if self._owner_account is None:
            return {}
        submitted = SubmittedReviews(
            source=self.pull_requests, account=self._owner_account
        )
        days_by_pull_request = {
            reference: days
            for reference, days in self._review_days_by_pull_request.items()
            if self.pull_requests.read_failure_of(repository=reference.repository)
            is None
        }
        self._read_together(references=days_by_pull_request)
        wanted = tuple(
            reference
            for reference, days in days_by_pull_request.items()
            if self._is_review_looked_for(reference=reference, days=days)
        )
        reviews = self.look.simultaneous_calls.answers(
            call=lambda reference: submitted.read_listed_review(
                reference=reference, first_listed=min(days_by_pull_request[reference])
            ),
            items=wanted,
        )
        return dict(zip(wanted, reviews, strict=True))

    def _is_review_looked_for(
        self, *, reference: PullRequestReference, days: Set[date]
    ) -> bool:
        """
        :param reference: A pull request of a repository that can be read.
        :param days: The days a list asked for its review.
        :return: Whether it is open, or was merged or asked for only lately.
        """
        record = self.pull_requests.pull_request(reference=reference)
        if record is None:
            return False
        merged_on = () if record.merged_at is None else (record.merged_at.date(),)
        return record.is_open or max((*days, *merged_on)) >= self._first_day_of_reviews

    @property
    def _first_day_of_reviews(self) -> date:
        """
        The first of the last :attr:`days_of_reviews`.
        """
        return (self.look.made_at - timedelta(days=self.days_of_reviews)).date()

    @cached_property
    def _review_days_by_pull_request(self) -> dict[PullRequestReference, set[date]]:
        """
        The days a list gave the owner each pull request to review, by whichever name;
        for one shown beside the lists alone, the first day there is.
        """
        days_by_pull_request: defaultdict[PullRequestReference, set[date]] = (
            defaultdict(set)
        )
        for work, days in self.shown.review_days_by_work.items():
            reference = self._pull_request_of(work=work)
            if reference is not None:
                days_by_pull_request[reference].update(days)
        for entry in self.shown.entries:
            if entry.task_kind is not TaskKind.REVIEW or entry.work is None:
                continue
            reference = self._pull_request_of(work=entry.work)
            if reference is not None and reference not in days_by_pull_request:
                days_by_pull_request[reference].add(date.min)
        return dict(days_by_pull_request)

    def _pull_request_of(self, *, work: WorkReference) -> PullRequestReference | None:
        """
        :param work: What a list held.
        :return: Its pull request, ``None`` without one.
        """
        if isinstance(work, IssueReference):
            return PullRequestReference(repository=work.repository, number=work.number)
        piece = self._piece_by_reference.get(work)
        if piece is None:
            return self._dropped_pull_requests.get(work)
        return piece.pull_request

    def _sent_reviews(self) -> Iterator[SentReview]:
        """
        :return: What the owner sent on pull requests lately, once a pull request and
            day; a review without a comment on a line is seen only where a list asked
            for it, and there once a commit.
        """
        if self._owner_account is None:
            return
        days = tuple(self._days_of_reviews(account=self._owner_account))
        references = tuple(dict.fromkeys(reference for reference, _ in days))
        self._read_together(references=references)
        line_counts = self.look.simultaneous_calls.answers(
            call=lambda reference: self.pull_requests.hand_written_line_count(
                reference=reference
            ),
            items=references,
        )
        count_by_pull_request = dict(zip(references, line_counts, strict=True))
        for reference, day in days:
            yield self._sent_review(
                reference=reference,
                day=day,
                changed_line_count=count_by_pull_request[reference],
            )

    def _days_of_reviews(
        self, *, account: GitHubAccount
    ) -> Iterator[tuple[PullRequestReference, date]]:
        """
        :param account: The owner's account.
        :return: Each pull request with a day :meth:`_sent_reviews` tells of.
        """
        rule = TypedCommentRule()
        comments_by_repository = self._answer_by_repository(
            call=lambda repository: self.comments_looked_at(repository=repository)
        )
        for repository, comments in comments_by_repository.items():
            listed = {
                reference.number: review
                for reference, review in self._listed_reviews.items()
                if reference.repository == repository and review.reviews
            }
            commented = {
                (comment.pull_request_number, comment.sent_at.date())
                for comment in comments
                if comment.author is not None
                and comment.author.is_same_account(other=account)
                and rule.is_typed(comment=comment)
            }
            for number, day in sorted(
                {
                    (number, day)
                    for number, day in commented
                    if number not in listed or day < listed[number].first_listed
                }
                | {
                    (number, day)
                    for number, review in listed.items()
                    for day in review.days
                }
            ):
                yield PullRequestReference(repository=repository, number=number), day

    def _sent_review(
        self,
        *,
        reference: PullRequestReference,
        day: date,
        changed_line_count: int | None,
    ) -> SentReview:
        """
        :param reference: A pull request.
        :param day: A day the owner commented on it.
        :param changed_line_count: How many lines somebody wrote it changes.
        :return: That they did.
        """
        work = self._reference_by_pull_request.get(reference)
        piece = self._piece_by_reference.get(work)
        record = self.pull_requests.pull_request(reference=reference)
        listed_review = self._listed_reviews.get(reference)
        return SentReview(
            pull_request=IssueReference(
                repository=reference.repository, number=reference.number
            ),
            day=day,
            covers_newest_commit=(
                listed_review is not None
                and record is not None
                and day in listed_review.days
                and listed_review.covers_commit(
                    commit=self._head_commit_of(record=record)
                )
            ),
            work=work,
            title=None if record is None else record.title,
            focus_area_name=next(
                iter(() if piece is None else piece.item.focus),
                self._usual_area_by_repository.get(reference.repository),
            ),
            changed_line_count=changed_line_count,
        )

    @property
    def _first_counted_merge(self) -> datetime:
        """
        The earliest moment merged pull requests are looked at one by one from.
        """
        return self.look.made_at - timedelta(days=self.days_of_merges)

    def _observed_merge(self, *, seen: SeenPullRequest) -> ObservedWork:
        """
        :param seen: A merged pull request of no plan.
        :return: It as finished work, for the area most plans of its repository serve.
        """
        work = IssueReference(repository=seen.repository, number=seen.number)
        return ObservedWork(
            work=work,
            title=seen.title,
            focus_area_name=self._usual_area_by_repository.get(seen.repository),
            is_started=True,
            pull_request=seen,
            last_real_change=seen.merged_on,
            end=self._merged_end(reference=seen.reference, merged_on=seen.merged_on),
        )

    @cached_property
    def _usual_area_by_repository(self) -> dict[Repository, str]:
        """
        The area the owner names for each repository, else the one most items in it
        serve, by the repository.
        """
        counts: defaultdict[Repository, Counter[str]] = defaultdict(Counter)
        for piece in self.pieces:
            counts[piece.repository].update(piece.item.focus[:1])
        return {
            repository: area_names.most_common(1)[0][0]
            for repository, area_names in counts.items()
            if area_names
        } | {
            other.repository: other.focus_area_name
            for other in self.owner.other_repositories
        }

    def _paper_days(self) -> Iterator[PaperDay]:
        """
        :return: Every day the owner or a session of theirs committed to a paper, as
            last read.
        """
        copies = self.look.copies_of(repositories=self.owner.paper_repositories)
        for repository, copy in copies.items():
            if copy is None:
                continue
            for day in copy.commit_history.days_written(
                is_counted=lambda commit: self.owner.worked_on_paper(
                    author=commit.author
                )
            ):
                yield PaperDay(repository=repository, day=day)

    def _observed_finished(
        self, *, reference: ItemReference, end: ObservedEnd
    ) -> ObservedWork:
        """
        :param reference: An item its plan finished and dropped.
        :param end: What says so.
        :return: What is seen of it now.
        """
        past = self.past.past_by_item[reference]
        return ObservedWork(
            work=reference,
            earlier_names=self._earlier_names_of(past=past),
            focus_area_name=past.last_record.area_name_in(
                plan_today=self._plan_today_of(reference=reference)
            ),
            is_started=past.started_on is not None,
            started_on=past.started_on,
            size=past.last_record.size,
            pull_request=self._seen_of_plans.get(
                self._dropped_pull_requests[reference]
            ),
            last_real_change=past.last_content_change,
            end=end,
        )

    def _earlier_names_of(self, *, past: ItemPast) -> tuple[ItemReference, ...]:
        """
        :param past: What the history says about an item.
        :return: What it was called before, without names other work has now.
        """
        return tuple(
            name
            for name in dict.fromkeys(past.earlier_names)
            if name not in self.past.past_by_item
        )

    def _with_changed_line_counts(
        self, *, works: Iterable[ObservedWork]
    ) -> tuple[ObservedWork, ...]:
        """
        :param works: What is seen of pieces of work now.
        :return: The same, finished work with how many lines somebody wrote it changed.
        """
        seen = tuple(works)
        counts = self.look.simultaneous_calls.answers(
            call=self._changed_line_count_of, items=seen
        )
        return tuple(
            work if count is None else replace(work, changed_line_count=count)
            for work, count in zip(seen, counts, strict=True)
        )

    def _changed_line_count_of(self, work: ObservedWork) -> int | None:
        """
        :param work: A piece of work.
        :return: How many lines somebody wrote it changed, asked only of work no look
            before knew it of; ``None`` when it is not finished or nothing says.
        """
        if work.end is None or work.end.state is not SetAsideReason.FINISHED:
            return None
        before = self.look.previous.work_by_name.get(work.work_name)
        if before is not None and before.changed_line_count is not None:
            return before.changed_line_count
        pull_request = self._pull_request_of(work=work.work)
        if (
            pull_request is None
            or self.pull_requests.read_failure_of(repository=pull_request.repository)
            is not None
        ):
            return None
        return self.pull_requests.hand_written_line_count(reference=pull_request)

    def _observed(self, *, piece: PlannedPiece) -> ObservedWork:
        """
        :param piece: An item of a plan.
        :return: What is seen of it now.
        """
        branch_work = self.branch_work_by_repository.get(piece.repository)
        days_worked_on = (
            ()
            if branch_work is None or piece.item.branch is None
            else branch_work.days_worked_on(branch_name=piece.item.branch)
        )
        planned = self.past.past_by_item[piece.reference]
        is_started = (
            bool(days_worked_on)
            or piece.item.pull_request_number is not None
            or (
                piece.item.branch is not None
                and (
                    piece.item.status in BEGUN_STATUSES
                    or (
                        branch_work is not None
                        and piece.item.branch in branch_work.history.tip_by_branch_name
                    )
                )
            )
        )
        page_url = self._page_url_of(piece=piece)
        return ObservedWork(
            work=piece.reference,
            title=piece.item.title,
            page_url=page_url,
            focus_area_name=next(iter(piece.item.focus), None),
            earlier_names=self._earlier_names_of(past=planned),
            is_started=is_started,
            started_on=min(
                filter(None, (*days_worked_on[:1], planned.started_on)), default=None
            )
            if is_started
            else None,
            last_real_change=max((planned.last_content_change, *days_worked_on)),
            waits_for=tuple(dict.fromkeys(self._items_waited_for_by(piece=piece))),
            is_blocked=(
                piece.item.status is ItemStatus.BLOCKED
                or any(blocker.strip() for blocker in piece.item.blockers)
            ),
            size=piece.item.size_estimate,
            pull_request=self._seen_of_plans.get(piece.pull_request),
            end=next(self._ends_of(piece=piece), None),
            set_aside_on=(
                None
                if piece.plan.set_aside_of(item=piece.item) is None
                else self.look.made_at.date()
            ),
            dates=tuple(
                replace(named, url=page_url)
                for named in sorted(
                    dict.fromkeys(
                        named
                        for sentence in piece.sentences
                        for named in sentence.dates()
                    ),
                    key=lambda named: named.day,
                )
            ),
        )

    def _seen_together(
        self, *, records: Mapping[PullRequestReference, PullRequestRecord]
    ) -> dict[PullRequestReference, SeenPullRequest]:
        """
        :param records: What GitHub says of pull requests now.
        :return: The same as the observations keep it.
        """
        # Read before the calls: each of them would begin reading every one.
        listed_reviews = self._listed_reviews
        seen = self.look.simultaneous_calls.answers(
            call=lambda reference: self._seen(
                reference=reference,
                record=records[reference],
                listed_review=listed_reviews.get(reference),
            ),
            items=records,
        )
        return dict(zip(records, seen, strict=True))

    @cached_property
    def _seen_of_plans(self) -> dict[PullRequestReference, SeenPullRequest]:
        """
        The pull request of each item that is observed, where it could be read.
        """
        references = (
            *(piece.pull_request for piece in self.pieces_looked_at),
            *(
                self._dropped_pull_requests[reference]
                for reference in self._end_by_dropped
            ),
        )
        return self._seen_together(
            records={
                reference: record
                for reference in references
                if (record := self._record_of(reference=reference)) is not None
            }
        )

    def _seen(
        self,
        *,
        reference: PullRequestReference,
        record: PullRequestRecord,
        listed_review: ListedReview | None,
    ) -> SeenPullRequest:
        """
        :param reference: A pull request.
        :param record: What GitHub says of it now.
        :param listed_review: What the owner sent on it as their list asked, ``None``
            where no list did.
        :return: The same as the observations keep it.
        """
        head_commit = self._head_commit_of(record=record)
        conversation_turn = self._conversation_turn_of(
            reference=reference, record=record
        )
        owner_turn = self._owner_turn_of(
            record=record, conversation_turn=conversation_turn
        )
        return SeenPullRequest(
            repository=reference.repository,
            number=reference.number,
            state=record.state,
            read_at=self.look.made_at,
            title=record.title,
            is_draft=record.draft,
            was_merged=record.was_merged,
            merged_on=None if record.merged_at is None else record.merged_at.date(),
            checks=record.check_state,
            conflicts_with_base=record.mergeable_state is MergeableState.DIRTY,
            head_commit=head_commit,
            changed_line_count=(
                self._open_line_count_of(reference=reference, record=record)
                if record.is_open
                else record.changed_line_count
            ),
            unsent_comment_count=(
                self.pull_requests.unsent_comment_count(reference=reference)
                if record.is_open
                else 0
            ),
            is_review_sent=(
                record.is_open
                and listed_review is not None
                and listed_review.covers_commit(commit=head_commit)
            ),
            open_thread_count=(
                record.unresolved_review_thread_count if record.is_open else 0
            ),
            owner_turn=owner_turn,
            is_colleagues_turn=(
                owner_turn is None
                and (
                    conversation_turn is ConversationTurn.COLLEAGUE
                    or (
                        record.unresolved_review_thread_count == 0
                        and record.asks_somebody_for_review
                    )
                )
            ),
            merge_credit=self._merge_credit_of(reference=reference, record=record),
        )

    def _owner_turn_of(
        self, *, record: PullRequestRecord, conversation_turn: ConversationTurn | None
    ) -> OwnerTurn | None:
        """
        :param record: What GitHub says of a pull request now.
        :param conversation_turn: Whom its open conversations wait for.
        :return: Why it waits for the owner, ``None`` when neither reason is seen.
        """
        if self._owner_account is None or not record.is_open:
            return None
        if record.asks_for_review_of(reviewer=self._owner_account):
            return OwnerTurn.REVIEW_REQUESTED
        if conversation_turn is ConversationTurn.OWNER:
            return OwnerTurn.CONVERSATIONS_ANSWERED
        return None

    def _conversation_turn_of(
        self, *, reference: PullRequestReference, record: PullRequestRecord
    ) -> ConversationTurn | None:
        """
        :param reference: A pull request.
        :param record: What GitHub says of it now.
        :return: Whom its open conversations wait for, ``None`` without one and where
            not every one of them is known.
        """
        if self._owner_account is None or not record.is_open:
            return None
        return ReviewConversations(
            source=self.pull_requests, account=self._owner_account
        ).turn_in(reference=reference, openings=record.unresolved_thread_openings or ())

    @staticmethod
    def _head_commit_of(*, record: PullRequestRecord) -> GitCommit | None:
        """
        :param record: What GitHub says of a pull request now.
        :return: Its newest commit, ``None`` when nothing says.
        """
        if record.head_commit is None:
            return None
        return GitCommit(object_hash=record.head_commit)

    def _open_line_count_of(
        self, *, reference: PullRequestReference, record: PullRequestRecord
    ) -> int | None:
        """
        :param reference: An open pull request.
        :param record: What GitHub says of it now.
        :return: How many lines somebody wrote it changes, asked only at a commit no
            look before saw it at; ``None`` when nothing says.
        """
        before = self._seen_before.get(reference)
        if (
            before is not None
            and before.head_commit is not None
            and before.head_commit.object_hash == record.head_commit
        ):
            return before.changed_line_count
        return self.pull_requests.hand_written_line_count(reference=reference)

    @cached_property
    def _seen_before(self) -> dict[PullRequestReference, SeenPullRequest]:
        """
        Each pull request the look before saw.
        """
        previous = self.look.previous
        of_works = (work.pull_request for work in previous.works)
        return {
            seen.reference: seen
            for seen in (*of_works, *previous.waiting_pull_requests)
            if seen is not None
        }

    def _merge_credit_of(
        self, *, reference: PullRequestReference, record: PullRequestRecord
    ) -> MergeCredit | None:
        """
        :param reference: A pull request.
        :param record: What GitHub says of it now.
        :return: Whose work it is, its commits asked for only when it was merged lately,
            nobody else opened it and no look before knew it to be the owner's; ``None``
            when nothing says.
        """
        if (
            not self.owner.is_known
            or record.merged_at is None
            or record.merged_at < self._first_counted_merge
        ):
            return None
        known = self._counted_credit_before.get(reference)
        if known is not None:
            return known
        if self.owner.is_opened_by_another(opener=record.author):
            return MergeCredit.SOMEBODY_ELSE
        authors = self.pull_requests.commit_authors(reference=reference)
        if authors is None:
            return None
        return self.owner.credit_of(opener=record.author, authors=authors)

    @cached_property
    def _counted_credit_before(self) -> dict[PullRequestReference, MergeCredit]:
        """
        The credit of each merged pull request the look before counted for the owner.
        """
        return {
            work.pull_request.reference: work.pull_request.merge_credit
            for work in self.look.previous.works
            if work.pull_request is not None
            and work.pull_request.merge_credit is not None
            and work.pull_request.merge_credit.is_counted
        }

    def _record_of(
        self, *, reference: PullRequestReference | None
    ) -> PullRequestRecord | None:
        """
        :param reference: A pull request, ``None`` for none.
        :return: What GitHub says of it now, ``None`` when it could not be read.
        """
        if reference is None:
            return None
        return self.live_pull_requests.pull_requests_by_repository.get(
            reference.repository, {}
        ).get(str(reference.number))

    def _items_waited_for_by(self, *, piece: PlannedPiece) -> Iterator[ItemReference]:
        """
        :param piece: An item of a plan.
        :return: Each item it cannot start before, every one of a plan it names whole.
        """
        for entry in piece.item.depends_on:
            named = (
                DependencyReference.from_text(text=entry)
                .qualified_in(plan_id=piece.reference.plan_id)
                .in_notes_of(notes_repository=piece.reference.notes_repository)
            )
            if isinstance(named, ItemReference):
                yield named
                continue
            for other in self.pieces:
                if self._plan_of(reference=other.reference) == named:
                    yield other.reference

    def _ends_of(self, *, piece: PlannedPiece) -> Iterator[ObservedEnd]:
        """
        :param piece: An item of a plan.
        :return: Every sign that it is over, the certain ones first.
        """
        day = self.look.made_at.date()
        past = self.past.past_by_item[piece.reference]
        if past.finished_on is not None:
            yield self._finished_end(reference=piece.reference)
        set_aside = piece.plan.set_aside_of(item=piece.item)
        if set_aside is not None:
            is_handover = isinstance(set_aside, HandoverRecord)
            yield ObservedEnd(
                state=(
                    SetAsideReason.HANDED_OVER
                    if is_handover
                    else SetAsideReason.DEFERRED
                ),
                certainty=ObservationCertainty.CERTAIN,
                proof_text=f"Its plan says: {set_aside.label}.",
                proof_url=set_aside.url or self._page_url_of(piece=piece),
                seen_at=day,
            )
        branch_work = self.branch_work_by_repository.get(piece.repository)
        if branch_work is not None:
            yield from sorted(
                (
                    *branch_work.ends_seen(
                        branch_name=piece.item.branch,
                        base_name=self._branch_below(piece=piece),
                        title=piece.item.title,
                        first_written=past.first_written,
                        day=day,
                    ),
                    *self._pull_request_ends(piece=piece),
                ),
                key=lambda end: end.certainty is ObservationCertainty.LIKELY,
            )
        yield from self._replacements_of(piece=piece)

    def _branch_below(self, *, piece: PlannedPiece) -> str | None:
        """
        :param piece: An item of a plan.
        :return: The branch its pull request is stacked on, ``None`` for one merged into
            the default branch or that could not be read.
        """
        record = self._record_of(reference=piece.pull_request)
        if record is None or record.merges_into_default_branch:
            return None
        return record.base

    def _finished_end(self, *, reference: ItemReference) -> ObservedEnd:
        """
        :param reference: An item its plan recorded finished.
        :return: That it did.
        """
        finished_on = self.past.past_by_item[reference].finished_on
        return ObservedEnd(
            state=SetAsideReason.FINISHED,
            certainty=ObservationCertainty.CERTAIN,
            proof_text=f"Its plan recorded it finished on {finished_on}.",
            seen_at=finished_on,
        )

    def _pull_request_ends(self, *, piece: PlannedPiece) -> Iterator[ObservedEnd]:
        """
        :param piece: An item of a plan.
        :return: That its pull request was merged, or closed without being merged.
        """
        reference = piece.pull_request
        record = self._record_of(reference=reference)
        if record is None or record.is_open:
            return
        ended_at = self.look.made_at
        if not record.was_merged:
            state = SetAsideReason.SUPERSEDED
            certainty = ObservationCertainty.LIKELY
            outcome = "closed without being merged"
        elif (
            record.merges_into_default_branch
            and self.branch_work_by_repository[reference.repository].lands_in_itself
        ):
            state = SetAsideReason.FINISHED
            certainty = ObservationCertainty.CERTAIN
            outcome = "merged"
            ended_at = record.merged_at or ended_at
        else:
            return
        yield ObservedEnd(
            state=state,
            certainty=certainty,
            proof_text=f"Its pull request #{reference.number} was {outcome}.",
            proof_url=reference.url,
            seen_at=ended_at.date(),
        )

    def _replacements_of(self, *, piece: PlannedPiece) -> Iterator[ObservedEnd]:
        """
        :param piece: An item of a plan.
        :return: Each sentence of its own or of other work saying that it was replaced.
        """
        own = (
            f"Its plan says: {sentence.text}"
            for sentence in piece.sentences
            if sentence.names_replacement
        )
        other = self.replacement_by_pull_request.get(piece.pull_request)
        for proof_text in (*own, *(() if other is None else (other,))):
            yield ObservedEnd(
                state=SetAsideReason.SUPERSEDED,
                certainty=ObservationCertainty.LIKELY,
                proof_text=proof_text,
                proof_url=self._page_url_of(piece=piece),
                seen_at=self.look.made_at.date(),
            )

    def _page_url_of(self, *, piece: PlannedPiece) -> str | None:
        """
        :param piece: An item of a plan.
        :return: Its card on the plan site, ``None`` for a hub without one.
        """
        address: SiteAddress | None = self.hub.site_address
        if address is None:
            return None
        return address.item_url(
            repository=piece.reference.notes_repository,
            plan_identifier=piece.reference.plan_id,
            item_identifier=piece.reference.item_identifier,
        )

    # %% the look before

    def _with_earlier_signs(self, *, work: ObservedWork) -> ObservedWork:
        """
        :param work: What is seen of a piece of work now.
        :return: The same, a proof seen before keeping its first day; when a source
            could not be read, also what only that source may have shown before.
        """
        before = self.look.previous.work_by_name.get(work.work_name)
        if before is None:
            return work
        is_source_unread = self.look.has_problem_with(
            names=self._names_of_sources_about(reference=work.work)
        )
        end = work.end
        if (
            end is None
            and before.end is not None
            and is_source_unread
            and before.end.state
            not in (SetAsideReason.HANDED_OVER, SetAsideReason.DEFERRED)
        ):
            end = before.end
        elif (
            end is not None
            and before.end is not None
            and end.is_same_proof_as(other=before.end)
        ):
            end = replace(end, seen_at=before.end.seen_at)
        last_changes = [work.last_real_change]
        pull_request = work.pull_request
        if pull_request is None and is_source_unread:
            pull_request = before.pull_request
        if is_source_unread and before.last_real_change is not None:
            last_changes.append(before.last_real_change)
        set_aside_on = work.set_aside_on
        if set_aside_on is not None and before.set_aside_on is not None:
            set_aside_on = before.set_aside_on
        return replace(
            work,
            end=end,
            set_aside_on=set_aside_on,
            pull_request=pull_request,
            last_real_change=max(last_changes),
        )

    def _names_of_sources_about(self, *, reference: ItemReference) -> tuple[str, ...]:
        """
        :param reference: An item of a plan.
        :return: The sources besides its plan that may show that it is over.
        """
        landing_names = tuple(
            repository.full_name for repository in self.landing_repositories
        )
        piece = self._piece_by_reference.get(reference)
        if piece is None:
            return landing_names
        return (
            *landing_names,
            piece.repository.full_name,
            RepositoryListing.PULL_REQUESTS.source_name(repository=piece.repository),
        )
