"""
The look at every plan, its history, the merged code and the pull requests, written down
as the observations a day's list is made from.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import cached_property
from itertools import chain
from pathlib import Path

from basstler.git.commit import GitCommit
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.pull_request_state import LivePullRequests, PullRequestRecord
from basstler.github.constants import MergeableState
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.dependencies import (
    DependencyReference,
    ItemReference,
    PlanReference,
)
from basstler.plan.exceptions import MissingPlanDirectory
from basstler.plan.model import HandoverRecord
from basstler.plan.structure import Item, Plan
from basstler.plan.validation import PlanValidator
from basstler.plan_site.exceptions import RegistryFileMissing, RegistryUnreadableError
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.locations import PrivateFolderLocation, SiteProjectLocation
from basstler.plan_site.work_observation.fetched_repository import FetchedRepository
from basstler.plan_site.work_observation.landed_work import (
    BranchWork,
    Landing,
    LandingMap,
)
from basstler.plan_site.work_observation.plan_past import (
    BEGUN_STATUSES,
    ItemPast,
    NotesHistory,
    PlansPast,
    PlanVersion,
)
from basstler.plan_site.work_observation.work_sentences import WorkSentence
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedSource,
    ObservedWork,
)
from basstler.recommender.private_inputs import SetAsideReason
from basstler.recommender.work_reference import WorkReferenceText
from basstler.shell_configuration import PersonalNotesSetting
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

    def copy_of(self, *, repository: Repository) -> FetchedRepository | None:
        """
        :param repository: A repository.
        :return: Its copy as fresh as it can be had: of an earlier look when the
            repository cannot be read now, ``None`` when it never could.
        """
        if repository not in self.copy_by_repository:
            copy = FetchedRepository.open_in(
                folder=self.folder, repository=repository, remote_root=self.remote_root
            )
            fetched = copy.fetch()
            self.record(
                name=repository.full_name,
                problem=(
                    None
                    if fetched.succeeded
                    else " ".join(fetched.error_output.split())
                ),
            )
            self.copy_by_repository[repository] = (
                copy if fetched.succeeded or copy.was_ever_fetched else None
            )
        return self.copy_by_repository[repository]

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

    skipped_plan_commits: frozenset[GitCommit] = frozenset()
    """
    The commits whose saved plans are left out.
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
        previous: Observations,
        skipped_plan_commits: frozenset[GitCommit] = frozenset(),
    ) -> StateGathering:
        """
        :param private_folder: The owner's private folder.
        :param made_at: When the look is.
        :param remote_root: Where repositories are fetched from.
        :param registry: See :attr:`registry`.
        :param landing_repositories: See :attr:`landing_repositories`.
        :param pull_requests: See :attr:`pull_requests`.
        :param previous: What the look before saw.
        :param skipped_plan_commits: See :attr:`skipped_plan_commits`.
        :return: The look, not taken yet.
        """
        return cls(
            look=SourceLook(
                folder=private_folder / PrivateFolderLocation.FETCHED_REPOSITORIES,
                remote_root=remote_root,
                made_at=made_at,
                previous=previous,
            ),
            registry=registry,
            landing_repositories=landing_repositories,
            pull_requests=pull_requests,
            skipped_plan_commits=skipped_plan_commits,
        )

    def observations(self) -> Observations:
        """
        :raises RegistryUnreadableError: If the registry was never read.
        :raises RegistryFileMissing: If its notes hold no hub file.
        :return: What is seen now, and what was seen before of the plans that cannot be
            read now.
        """
        finished_earlier = (
            self._observed_finished(reference=reference, past=past)
            for reference, past in self.past.past_by_item.items()
            if past.finished_on is not None
            and reference not in self._piece_by_reference
        )
        seen = [
            self._with_earlier_signs(work=work)
            for work in chain(
                (self._observed(piece=piece) for piece in self.pieces),
                finished_earlier,
            )
        ]
        unread = (
            work
            for work in self.look.previous.works
            if isinstance(work.work, ItemReference)
            and self._plan_of(reference=work.work) not in self._read_plans
        )
        return Observations(
            made_at=self.look.made_at,
            sources=tuple(self.look.source_by_name.values()),
            works=(*seen, *unread),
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
        copy = self.look.copy_of(repository=self.registry)
        if copy is None:
            raise RegistryUnreadableError(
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
    def past(self) -> PlansPast:
        """
        What the history of every plan that can be read says.

        :raises yaml.YAMLError: If a saved plan that is not skipped is no YAML.
        """
        histories = []
        for repository in self.hub.listed_repositories:
            copy = self.look.copy_of(repository=repository)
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
        return PlansPast.from_histories(histories=histories)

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

    # %% the code

    @cached_property
    def landing_map(self) -> LandingMap | None:
        """
        Where work ends up, ``None`` while one of :attr:`landing_repositories` was never
        read, since work would seem to end up in its fork then.
        """
        landings = []
        for repository in self.landing_repositories:
            copy = self.look.copy_of(repository=repository)
            if copy is None:
                return None
            landings.append(
                Landing(repository=repository, history=copy.commit_history())
            )
        return LandingMap(landings=tuple(landings))

    @cached_property
    def branch_work_by_repository(self) -> dict[Repository, BranchWork]:
        """
        The branches of every repository the plans' work is in that can be read.
        """
        if self.landing_map is None:
            return {}
        copies = {
            repository: self.look.copy_of(repository=repository)
            for repository in dict.fromkeys(piece.repository for piece in self.pieces)
        }
        return {
            repository: self.landing_map.branch_work_of(
                repository=repository, history=copy.commit_history()
            )
            for repository, copy in copies.items()
            if copy is not None
        }

    @cached_property
    def live_pull_requests(self) -> LivePullRequests:
        """
        The pull requests of the plans' work.
        """
        live = self.pull_requests.live_pull_requests_of(
            references=[
                piece.pull_request
                for piece in self.pieces
                if piece.pull_request is not None
                and self.look.is_read_now(repository=piece.repository)
                and piece.repository in self.branch_work_by_repository
            ]
        )
        for repository in dict.fromkeys(
            (*live.pull_requests_by_repository, *live.read_failures)
        ):
            failure = live.read_failures.get(repository)
            self.look.record(
                name=self._pull_requests_of(repository=repository),
                problem=None if failure is None else failure.error_message(),
            )
        return live

    @staticmethod
    def _pull_requests_of(*, repository: Repository) -> str:
        """
        :param repository: A repository.
        :return: The name of its pull requests as a source.
        """
        return f"pull requests of {repository}"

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

    def _observed_finished(
        self, *, reference: ItemReference, past: ItemPast
    ) -> ObservedWork:
        """
        :param reference: An item its plan finished and dropped.
        :param past: What the history says about it.
        :return: What is seen of it now.
        """
        plan_today = PlanVersion(
            manifest=self.past.manifest_by_plan[self._plan_of(reference=reference)]
        )
        return ObservedWork(
            work=reference,
            earlier_names=self._earlier_names_of(past=past),
            focus_area_name=past.last_record.area_name_in(plan_today=plan_today),
            is_started=past.started_on is not None,
            started_on=past.started_on,
            size=past.last_record.size,
            changed_line_count=self._changed_line_count_of(
                reference=reference,
                pull_request=past.last_record.pull_request_in(plan_today=plan_today),
            ),
            last_real_change=past.last_content_change,
            end=self._finished_end(reference=reference),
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

    def _changed_line_count_of(
        self, *, reference: ItemReference, pull_request: PullRequestReference | None
    ) -> int | None:
        """
        :param reference: A finished item.
        :param pull_request: Its pull request, ``None`` without one.
        :return: How many lines it changed, asked only of an item no look before knew it
            of; ``None`` when nothing says.
        """
        work_name = WorkReferenceText().caseless_name_of(reference=reference)
        before = self.look.previous.work_by_name.get(work_name)
        if before is not None and before.changed_line_count is not None:
            return before.changed_line_count
        if (
            pull_request is None
            or self.pull_requests.read_failure_of(repository=pull_request.repository)
            is not None
        ):
            return None
        return self.pull_requests.changed_line_count(reference=pull_request)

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
        end = next(self._ends_of(piece=piece), None)
        return ObservedWork(
            work=piece.reference,
            title=piece.item.title,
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
            size=piece.item.size_estimate,
            pull_request=self._seen_pull_request_of(piece=piece),
            changed_line_count=(
                self._changed_line_count_of(
                    reference=piece.reference, pull_request=piece.pull_request
                )
                if end is not None and end.state is SetAsideReason.FINISHED
                else None
            ),
            end=end,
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

    def _seen_pull_request_of(self, *, piece: PlannedPiece) -> SeenPullRequest | None:
        """
        :param piece: An item of a plan.
        :return: Its pull request as it is now, ``None`` without one that could be read.
        """
        reference = piece.pull_request
        record = self._record_of(reference=reference)
        if record is None:
            return None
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
            changed_line_count=record.changed_line_count,
            unsent_comment_count=(
                self.pull_requests.unsent_comment_count(reference=reference)
                if record.is_open
                else 0
            ),
        )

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
                        title=piece.item.title,
                        first_written=past.first_written,
                        day=day,
                    ),
                    *self._pull_request_ends(piece=piece),
                ),
                key=lambda end: end.certainty is ObservationCertainty.LIKELY,
            )
        yield from self._replacements_of(piece=piece)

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
        return replace(
            work,
            end=end,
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
            self._pull_requests_of(repository=piece.repository),
        )
