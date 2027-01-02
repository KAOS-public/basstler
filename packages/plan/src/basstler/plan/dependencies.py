"""
What a ``depends_on`` entry names: the entry parsed, the item or plan it resolves to - in
this plan or, through a plans directory, in another - and its readiness.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.github.pull_request_state import LivePullRequests, LiveState
from basstler.github.repository import PullRequestReference, Repository

# the module, as the validator reads other plans through this one
from basstler.plan import validation
from basstler.plan.model import (
    ManifestKey,
    DependencyReferenceSyntax,
    HandoverRecord,
    PlanDocument,
    PlanItem,
    PlanManifest,
    SetAside,
)
from basstler.plan.structure import Item, Plan, PlannedWork

# %% references


@dataclass(frozen=True, kw_only=True)
class DependencyReference(ABC):
    """
    One parsed ``depends_on`` entry: an item, or every item of another plan, in the
    notes it is written in or, as ``<owner>/<name>:<plan-id>``, in another repository's.
    """

    plan_id: str | None = None
    """
    The plan the entry names, or ``None`` when it named none.
    """

    notes_repository: Repository | None = None
    """
    The repository whose notes hold :attr:`plan_id`, or ``None`` for the notes the entry
    is written in.
    """

    @classproperty
    def separator(cls) -> str:
        """
        Separates the plan id from what the entry names within that plan.
        """
        return DependencyReferenceSyntax.SEPARATOR

    @classproperty
    def repository_separator(cls) -> str:
        """
        Separates the repository whose notes hold the plan from the plan.
        """
        return DependencyReferenceSyntax.REPOSITORY_SEPARATOR

    @classmethod
    def from_text(cls, *, text: str) -> DependencyReference:
        """
        Parse one raw ``depends_on`` entry.

        :param text: The entry as written in the manifest.
        :return: The parsed reference, whose :attr:`is_well_formed` says whether the
            text was a reference at all.
        """
        repository_text, repository_separator, within_notes = text.rpartition(
            cls.repository_separator
        )
        notes_repository = None
        if repository_separator and Repository.is_full_name(text=repository_text):
            notes_repository = Repository.parse(text=repository_text)
        else:
            within_notes = text
        plan_id, separator, named = within_notes.partition(cls.separator)
        if not separator and notes_repository is None:
            return ItemReference(item_identifier=plan_id)
        if not separator or named == PlanReference.every_item:
            return PlanReference(plan_id=plan_id, notes_repository=notes_repository)
        return ItemReference(
            item_identifier=named, plan_id=plan_id, notes_repository=notes_repository
        )

    @classmethod
    def read_other_plans(
        cls, *, plan_identifier: str, entries: Iterable[str]
    ) -> set[str]:
        """
        :param plan_identifier: The plan the entries are written in.
        :param entries: Raw ``depends_on`` entries.
        :return: The ids of the plans other than *plan_identifier* the entries name in
            the notes they are written in.
        """
        references = (cls.from_text(text=entry) for entry in entries)
        return {
            reference.plan_id
            for reference in references
            if reference.plan_id is not None
            and reference.plan_id != plan_identifier
            and not reference.names_another_repository
        }

    @property
    def text(self) -> str:
        """
        The entry as a manifest writes it.
        """
        if self.notes_repository is None:
            return self.text_within_notes
        return (
            f"{self.notes_repository.full_name}{self.repository_separator}"
            f"{self.text_within_notes}"
        )

    @property
    @abstractmethod
    def text_within_notes(self) -> str:
        """
        The entry as a manifest of the notes holding its plan writes it.
        """

    @abstractmethod
    def written_in(self, *, plan_id: str | None) -> DependencyReference:
        """
        :param plan_id: The plan whose manifest is to write this reference.
        :return: This reference as that manifest writes it: a bare id for an item of
            that plan.
        """

    @property
    def names_another_plan(self) -> bool:
        """
        Whether this reference reaches outside the plan it is written in.
        """
        return self.plan_id is not None

    @property
    def names_another_repository(self) -> bool:
        """
        Whether this reference reaches into the notes of another repository.
        """
        return self.notes_repository is not None

    def in_notes_of(
        self, *, notes_repository: Repository | None
    ) -> DependencyReference:
        """
        :param notes_repository: The repository whose notes this reference was read
            from, or ``None`` for the notes everything else is read from.
        :return: This reference naming that repository, unless it names one already.
        """
        if self.notes_repository is not None:
            return self
        return replace(self, notes_repository=notes_repository)

    def relative_to(
        self, *, notes_repository: Repository | None
    ) -> DependencyReference:
        """
        :param notes_repository: The repository whose notes are to write this reference.
        :return: This reference as those notes write it: naming no repository when it
            names theirs.
        """
        if notes_repository is None or self.notes_repository != notes_repository:
            return self
        return replace(self, notes_repository=None)

    @property
    def is_well_formed(self) -> bool:
        """
        Whether every part is present and none carries a further separator - a third
        segment would have to name a plan inside a plan, which means nothing.
        """
        return all(
            part
            and self.separator not in part
            and self.repository_separator not in part
            for part in self.named_parts
        )

    @property
    @abstractmethod
    def named_parts(self) -> list[str]:
        """
        The ids the entry is made of, plan first.
        """

    @abstractmethod
    def qualified_in(self, *, plan_id: str) -> DependencyReference:
        """
        :param plan_id: The plan whose manifest wrote this reference.
        :return: This reference naming the plan it reaches into.
        """

    @abstractmethod
    def resolve_in(self, *, plan: Plan) -> Dependency:
        """
        :param plan: The plan this reference names.
        :return: What the reference names within it.
        """

    @abstractmethod
    def named_items(self, *, manifest: PlanManifest) -> list[PlanItem]:
        """
        :param manifest: The manifest of the plan this reference names.
        :return: Every item the reference names within it, in manifest order.
        """


@dataclass(frozen=True, kw_only=True)
class ItemReference(DependencyReference):
    """
    A ``depends_on`` entry naming one item: of the plan it is written in, ``<plan-id>/
    <item-id>`` of another, or ``<owner>/<name>:<plan-id>/<item-id>`` of a plan in
    another repository's notes.
    """

    item_identifier: str
    """
    The referenced item's own id.
    """

    @property
    def text_within_notes(self) -> str:
        if self.plan_id is None:
            return self.item_identifier
        return f"{self.plan_id}{self.separator}{self.item_identifier}"

    def written_in(self, *, plan_id: str | None) -> ItemReference:
        if self.plan_id != plan_id or self.notes_repository is not None:
            return self
        return ItemReference(item_identifier=self.item_identifier)

    @property
    def named_parts(self) -> list[str]:
        if self.plan_id is None:
            return [self.item_identifier]
        return [self.plan_id, self.item_identifier]

    def qualified_in(self, *, plan_id: str) -> ItemReference:
        if self.plan_id is not None:
            return self
        return ItemReference(item_identifier=self.item_identifier, plan_id=plan_id)

    def resolve_in(self, *, plan: Plan) -> Dependency:
        item = plan.items_by_identifier.get(self.item_identifier)
        if item is None:
            return UnresolvedDependency(reference=self)
        return ItemDependency(reference=self, item=item, plan=plan)

    def named_items(self, *, manifest: PlanManifest) -> list[PlanItem]:
        return [manifest.item_named(identifier=self.item_identifier)]


@dataclass(frozen=True, kw_only=True)
class PlanReference(DependencyReference):
    """
    A ``depends_on`` entry naming every item of another plan, as ``<plan-id>/*``, or as
    ``<owner>/<name>:<plan-id>`` of a plan in another repository's notes.
    """

    plan_id: str
    """
    The plan depended on.
    """

    @classproperty
    def every_item(cls) -> str:
        """
        Stands after the separator for every item of the plan.
        """
        return DependencyReferenceSyntax.EVERY_ITEM

    @property
    def text_within_notes(self) -> str:
        if self.notes_repository is not None:
            return self.plan_id
        return DependencyReferenceSyntax.every_item_of(plan_id=self.plan_id)

    def written_in(self, *, plan_id: str | None) -> PlanReference:
        return self

    @property
    def named_parts(self) -> list[str]:
        return [self.plan_id]

    def qualified_in(self, *, plan_id: str) -> PlanReference:
        return self

    def resolve_in(self, *, plan: Plan) -> Dependency:
        return PlanDependency(reference=self, plan=plan)

    def named_items(self, *, manifest: PlanManifest) -> list[PlanItem]:
        return manifest.items


# %% dependencies


@dataclass(frozen=True, kw_only=True)
class Dependency(ABC):
    """
    The role a plan or an item plays for the item whose ``depends_on`` entry names it.

    Every entry yields one dependency: one that names nothing is an
    :class:`UnresolvedDependency`.
    """

    reference: DependencyReference
    """
    The entry this dependency was read from.
    """

    @property
    @abstractmethod
    def target(self) -> PlannedWork | None:
        """
        The planned work the entry names, or ``None`` when nothing resolves it.
        """

    @property
    def is_in_another_plan(self) -> bool:
        """
        Whether this dependency lives outside the plan being rendered.
        """
        return self.reference.names_another_plan

    @property
    def title(self) -> str | None:
        """
        The title of what the entry names, or ``None`` when nothing resolves it.
        """
        return self.target.title if self.target is not None else None

    @property
    def names_experiment(self) -> bool:
        """
        Whether the entry names an experiment, which a verdict item decides on.
        """
        return self.target is not None and self.target.is_experiment

    @property
    @abstractmethod
    def live_state(self) -> LiveState | None:
        """
        The referenced item's live GitHub state as last classified, or ``None`` when the
        entry names no single item.
        """

    @property
    @abstractmethod
    def onward_references(self) -> list[DependencyReference]:
        """
        What the named target itself depends on, each reference naming its plan.
        """

    @property
    @abstractmethod
    def item_dependencies(self) -> list[ItemDependency]:
        """
        One dependency on each item the entry names, in manifest order.
        """

    @property
    @abstractmethod
    def pull_request_references(self) -> list[PullRequestReference]:
        """
        The pull request of every item the entry names that has one.
        """

    @property
    def is_deferred(self) -> bool:
        """
        Whether what the entry names is deferred, and so never unblocks its dependents.
        """
        return self.target is not None and self.target.is_deferred

    @property
    @abstractmethod
    def set_aside(self) -> SetAside | None:
        """
        Why what the entry names is not worked on for now, ``None`` while it is.
        """

    def is_ready_to_unblock_dependents(self) -> bool:
        """
        Whether a dependent item can safely start stacking its own branch on this
        dependency; never for an entry nothing resolves.
        """
        return self.target is not None and self.target.is_ready_to_unblock_dependents()

    def is_ready_for_dependent_review(self) -> bool:
        """
        Whether a dependent item's own pull request is worth reviewing behind this
        dependency; never for an entry nothing resolves.
        """
        return self.target is not None and self.target.is_ready_for_dependent_review()

    @abstractmethod
    def is_ready_once_landed(self, *, landed: ItemReference) -> bool:
        """
        :param landed: An item, its reference naming its plan.
        :return: Whether a dependent item can start stacking its own branch on this
            dependency once that item landed; never for an entry nothing resolves.
        """

    @abstractmethod
    def classify_live_state(
        self,
        *,
        live_pull_requests: LivePullRequests,
    ) -> None:
        """
        Fill in the live GitHub state and the pull request of every item this dependency
        names, against the repository that item's own plan uses.

        :param live_pull_requests: What was read of the plans' repositories.
        """


@dataclass(frozen=True, kw_only=True)
class ItemDependency(Dependency):
    """
    A ``depends_on`` entry that named an item, and the plan holding it.
    """

    item: Item
    """
    The item the entry names.
    """

    plan: Plan
    """
    The plan holding that item.
    """

    @property
    def target(self) -> Item:
        return self.item

    @property
    def set_aside(self) -> SetAside | None:
        return self.plan.set_aside_of(item=self.item)

    @property
    def repository(self) -> Repository:
        """
        The repository this dependency's pull request lives in.
        """
        return self.plan.repository_of(item=self.item)

    @property
    def live_state(self) -> LiveState:
        return self.item.live_state

    @property
    def item_dependencies(self) -> list[ItemDependency]:
        return [self]

    @property
    def onward_references(self) -> list[DependencyReference]:
        return [
            DependencyReference.from_text(text=entry)
            .qualified_in(plan_id=self.plan.id)
            .in_notes_of(notes_repository=self.reference.notes_repository)
            for entry in self.item.depends_on
        ]

    @property
    def pull_request_references(self) -> list[PullRequestReference]:
        if self.item.pull_request_number is None:
            return []
        return [
            PullRequestReference(
                repository=self.repository, number=self.item.pull_request_number
            )
        ]

    def is_ready_once_landed(self, *, landed: ItemReference) -> bool:
        return (
            self.item.is_ready_to_unblock_dependents()
            or self.reference.qualified_in(plan_id=self.plan.id) == landed
        )

    @property
    def draft_pull_request(self) -> PullRequestReference | None:
        """
        The open draft pull request that alone keeps this dependency from unblocking its
        dependents, or ``None`` when no draft does.
        """
        if (
            self.item.live_state is not LiveState.OPEN_DRAFT
            or self.item.is_effectively_done()
        ):
            return None
        return PullRequestReference(
            repository=self.repository, number=self.item.pull_request_number
        )

    def classify_live_state(
        self,
        *,
        live_pull_requests: LivePullRequests,
    ) -> None:
        self.item.live_state = LiveState.classify(
            pull_request_number=self.item.pull_request_number,
            repository=self.repository,
            live_pull_requests=live_pull_requests,
        )
        if self.item.pull_request_number is None:
            return
        [self.item.pull_request_reference] = self.pull_request_references
        self.item.pull_request_record = (
            live_pull_requests.pull_requests_by_repository.get(self.repository, {}).get(
                str(self.item.pull_request_number)
            )
        )


@dataclass(frozen=True, kw_only=True)
class PlanDependency(Dependency):
    """
    A ``depends_on`` entry that named every item of another plan.
    """

    plan: Plan
    """
    The plan depended on.
    """

    @property
    def target(self) -> Plan:
        return self.plan

    @property
    def set_aside(self) -> SetAside | None:
        return self.plan.set_aside

    @property
    def item_dependencies(self) -> list[ItemDependency]:
        return [
            ItemDependency(
                reference=ItemReference(
                    item_identifier=item.identifier,
                    plan_id=self.plan.id,
                    notes_repository=self.reference.notes_repository,
                ),
                item=item,
                plan=self.plan,
            )
            for item in self.plan.items
        ]

    @property
    def live_state(self) -> None:
        return None

    @property
    def onward_references(self) -> list[DependencyReference]:
        return [dependency.reference for dependency in self.item_dependencies]

    @property
    def pull_request_references(self) -> list[PullRequestReference]:
        return [
            reference
            for dependency in self.item_dependencies
            for reference in dependency.pull_request_references
        ]

    def is_ready_once_landed(self, *, landed: ItemReference) -> bool:
        return (
            self.plan.has_held_items
            and not self.is_deferred
            and all(
                dependency.is_ready_once_landed(landed=landed)
                for dependency in self.item_dependencies
                if not dependency.is_deferred
            )
        )

    def classify_live_state(
        self,
        *,
        live_pull_requests: LivePullRequests,
    ) -> None:
        for dependency in self.item_dependencies:
            dependency.classify_live_state(live_pull_requests=live_pull_requests)


@dataclass(frozen=True, kw_only=True)
class DependencyWithoutTarget(Dependency, ABC):
    """
    A ``depends_on`` entry that resolves to no planned work, and so is never ready, in
    either sense.
    """

    @property
    def remarks(self) -> list[str]:
        """
        What a reader of the entry is told besides its text.
        """
        return []

    @property
    def target(self) -> None:
        return None

    @property
    def set_aside(self) -> None:
        return None

    @property
    def live_state(self) -> None:
        return None

    @property
    def onward_references(self) -> list[DependencyReference]:
        return []

    @property
    def item_dependencies(self) -> list[ItemDependency]:
        return []

    @property
    def pull_request_references(self) -> list[PullRequestReference]:
        return []

    def is_ready_once_landed(self, *, landed: ItemReference) -> bool:
        return False

    def classify_live_state(
        self,
        *,
        live_pull_requests: LivePullRequests,
    ) -> None:
        """See :meth:`Dependency.classify_live_state` - nothing to classify,
        since this entry named no item."""


@dataclass(frozen=True, kw_only=True)
class UnresolvedDependency(DependencyWithoutTarget):
    """A ``depends_on`` entry that named nothing - a plan, or an item, that
    doesn't exist.

    :meth:`PlanValidator.validate` rejects such an entry outright, so one only reaches
    a reader that renders without validating first.
    """


@dataclass(frozen=True, kw_only=True)
class RefusedPlanDependency(DependencyWithoutTarget):
    """
    A ``depends_on`` entry naming a plan whose own values keep it from being read.
    """

    @property
    def remarks(self) -> list[str]:
        """
        :attr:`DependencyWithoutTarget.remarks`, saying the plan was not read.
        """
        return ["its plan could not be read"]


@dataclass(frozen=True, kw_only=True)
class UnverifiedDependency(DependencyWithoutTarget):
    """
    A ``depends_on`` entry naming a plan in another repository's notes that could not be
    read, so whether it names anything is not known.
    """

    @property
    def live_state(self) -> LiveState:
        """
        :meth:`DependencyWithoutTarget.live_state`, except that the notes it names are
        reported unreadable.
        """
        return LiveState.REPOSITORY_UNREADABLE


# %% reading another repository's plans


class RepositoryPlansReader(Interface):
    """
    Reads the plans another repository's notes hold.
    """

    @abstractmethod
    def read(self, *, repository: Repository) -> PlanDirectory | None:
        """
        :param repository: The repository whose notes hold the plans.
        :return: Its plans, or ``None`` when its notes cannot be read.
        """


# %% resolution


@dataclass(kw_only=True)
class PlanDirectory:
    """
    The directory holding every plan's own ``<plan-id>/`` subdirectory, which a cross-
    plan ``depends_on`` entry resolves against, reading a manifest only once a reference
    names its plan.
    """

    directory: Path
    """
    Where the plans live, one subdirectory per plan, named by its id.
    """

    plans_by_id: dict[str, Plan] = field(default_factory=dict)
    """The manifests read so far, keyed by plan id - filled in on demand by
    :meth:`plan`, so a plan appears here only once something named it."""

    repository: Repository | None = None
    """
    The repository whose notes these plans are, where known: a reference naming it is
    resolved here, never read again from that repository.
    """

    other_repositories: RepositoryPlansReader | None = None
    """
    Reads the plans of another repository's notes the first time a reference names it,
    or ``None`` when no other repository's notes can be read.
    """

    plans_by_repository: dict[Repository, PlanDirectory | None] = field(
        default_factory=dict
    )
    """
    The plans of each other repository's notes read so far, ``None`` for notes that
    could not be read.
    """

    def plan(self, *, plan_id: str | None) -> Plan | None:
        """
        Look one plan up by id, reading its manifest the first time.

        :param plan_id: The plan's own ``id``, which is also its directory's name.
        :return: That plan, or ``None`` if the directory doesn't hold it.
        """
        if plan_id is None:
            return None
        if plan_id in self.plans_by_id:
            return self.plans_by_id[plan_id]
        manifest = self.manifest(plan_id=plan_id)
        if manifest is None or self.cannot_read(manifest=manifest):
            return None
        plan = Plan.from_mapping(data=manifest.content)
        self.plans_by_id[plan_id] = plan
        return plan

    def cannot_read(self, *, manifest: PlanManifest) -> bool:
        """
        :param manifest: A plan of the directory.
        :return: Whether a value of its own keeps it from being read.
        """
        return validation.PlanValidator(manifest=manifest.content).cannot_be_read

    def manifest(self, *, plan_id: str) -> PlanManifest | None:
        """
        :param plan_id: A plan's own ``id``, which is also its directory's name.
        :return: Its manifest as loaded, or ``None`` if the directory doesn't hold it.
        """
        manifest_path = self.directory / plan_id / PlanDocument.MANIFEST
        if not manifest_path.is_file():
            return None
        return PlanManifest.from_file(path=manifest_path)

    @cached_property
    def references_by_branch(self) -> dict[str, list[ItemReference]]:
        """
        Every item of every plan in the directory that names a branch, keyed by that
        branch; a manifest that is no mapping names none.
        """
        references: dict[str, list[ItemReference]] = {}
        for manifest in self.manifests_naming_their_plan:
            for item in manifest.items:
                if item.branch and isinstance(item.branch, str):
                    references.setdefault(item.branch, []).append(
                        ItemReference(
                            item_identifier=item.identifier,
                            plan_id=manifest.identifier,
                        )
                    )
        return references

    @property
    def manifests_naming_their_plan(self) -> list[PlanManifest]:
        """
        Every manifest in the directory that is a mapping with an id.
        """
        paths = sorted(self.directory.glob(f"*/{PlanDocument.MANIFEST}"))
        manifests = (PlanManifest.from_file(path=path) for path in paths)
        return [
            manifest
            for manifest in manifests
            if isinstance(manifest.content, dict)
            and ManifestKey.IDENTIFIER.key in manifest.content
        ]

    def items_naming(self, *, reference_text: str) -> list[str]:
        """
        :param reference_text: An entry naming another plan, as a manifest writes it.
        :return: Every item of a plan in the directory whose ``depends_on`` holds it, as
            ``<plan-id>/<item-id>``.
        """
        return [
            ItemReference(
                item_identifier=item.identifier, plan_id=manifest.identifier
            ).text
            for manifest in self.manifests_naming_their_plan
            for item in manifest.items
            if reference_text in item.dependencies
        ]

    def plans_of(self, *, repository: Repository) -> PlanDirectory | None:
        """
        :param repository: Another repository whose notes hold plans.
        :return: Its plans, read the first time they are asked for, or ``None`` when its
            notes cannot be read.
        """
        if repository not in self.plans_by_repository:
            self.plans_by_repository[repository] = (
                self.other_repositories.read(repository=repository)
                if self.other_repositories is not None
                else None
            )
        return self.plans_by_repository[repository]

    def plan_named(self, *, reference: DependencyReference) -> Plan | None:
        """
        :param reference: A reference naming another plan, here or in another
            repository's notes.
        :return: That plan, or ``None`` when its notes do not hold it or cannot be read.
        """
        local = reference.relative_to(notes_repository=self.repository)
        if local.notes_repository is None:
            return self.plan(plan_id=local.plan_id)
        plans = self.plans_of(repository=local.notes_repository)
        return plans.plan(plan_id=local.plan_id) if plans is not None else None

    def resolve(self, *, reference: DependencyReference) -> Dependency:
        """
        Resolve one cross-plan reference to what it names.

        :param reference: A reference naming another plan, here or in another
            repository's notes.
        :return: The resolved dependency; an :class:`UnverifiedDependency` when the
            notes it names cannot be read, a :class:`RefusedPlanDependency` when the
            plan cannot be read, an :class:`UnresolvedDependency` when the plan, or the
            item it names within, doesn't exist.
        """
        local = reference.relative_to(notes_repository=self.repository)
        if (
            local.notes_repository is not None
            and self.plans_of(repository=local.notes_repository) is None
        ):
            return UnverifiedDependency(reference=local)
        plan = self.plan_named(reference=local)
        if plan is not None:
            return local.resolve_in(plan=plan)
        if self.holds_plan_named(reference=local):
            return RefusedPlanDependency(reference=local)
        return UnresolvedDependency(reference=local)

    def holds_plan_named(self, *, reference: DependencyReference) -> bool:
        """
        :param reference: A reference naming another plan.
        :return: Whether the notes it names hold that plan.
        """
        plans = self
        if reference.notes_repository is not None:
            plans = self.plans_of(repository=reference.notes_repository)
        return plans.manifest(plan_id=reference.plan_id) is not None


@dataclass(kw_only=True)
class DependencyResolver:
    """
    Every ``depends_on`` entry one plan writes, resolved to what it names.

    The single place an entry becomes a dependency, so the readiness rule, the chips and
    the sidebar lists cannot disagree about what an entry means. Only the plans some
    entry actually names are read; the rest of the plans directory is never touched.
    """

    plan: Plan
    """
    The plan whose entries are being resolved.
    """

    plan_directory: PlanDirectory | None = None
    """
    The other plans an entry naming another plan resolves against, or ``None`` when only
    this plan's own items are available.
    """

    dependencies_by_reference: dict[str, Dependency] = field(init=False)
    """
    What each entry resolved to, keyed by the entry that names it: each of this plan's
    own items by its bare id, plus every entry its items write.
    """

    def __post_init__(self) -> None:
        """
        Index each item of the plan as a dependency, by its id.
        """
        self.dependencies_by_reference = {
            item.identifier: ItemDependency(
                reference=ItemReference(item_identifier=item.identifier),
                item=item,
                plan=self.plan,
            )
            for item in self.plan.items
        }
        for item in self.plan.items:
            self.dependencies_of(item=item)

    def resolve(self, *, dependency_identifier: str) -> Dependency:
        """
        Resolve one ``depends_on`` entry to what it names.

        :param dependency_identifier: The entry, as the manifest wrote it.
        :return: The dependency it names, or an :class:`UnresolvedDependency`
            when nothing does - never nothing at all, so no reader can skip
            past a mistyped entry as though the item had one dependency
            fewer.
        """
        known = self.dependencies_by_reference.get(dependency_identifier)
        if known is not None:
            return known
        reference = DependencyReference.from_text(text=dependency_identifier)
        resolved: Dependency = UnresolvedDependency(reference=reference)
        if reference.names_another_plan and self.plan_directory is not None:
            resolved = self.plan_directory.resolve(reference=reference)
        self.dependencies_by_reference[dependency_identifier] = resolved
        return resolved

    def collect_plans_depended_on(self) -> list[str]:
        """
        :return: The ids of every plan :attr:`plan` depends on, directly or through
            another plan, sorted; a plan :attr:`plan_directory` lacks is named but not
            followed.
        """
        found: set[str] = set()
        pending = [self.plan]
        while pending:
            depending = pending.pop()
            named = (
                DependencyReference.read_other_plans(
                    plan_identifier=depending.id,
                    entries=(
                        entry for item in depending.items for entry in item.depends_on
                    ),
                )
                - found
                - {self.plan.id}
            )
            found |= named
            if self.plan_directory is None:
                continue
            pending.extend(
                depended_on
                for depended_on in (
                    self.plan_directory.plan(plan_id=plan_id)
                    for plan_id in sorted(named)
                )
                if depended_on is not None
            )
        return sorted(found)

    @property
    def pull_request_references(self) -> list[PullRequestReference]:
        """
        The pull request of every item an entry here names that has one, each once.
        """
        return list(
            dict.fromkeys(
                reference
                for dependency in self.dependencies_by_reference.values()
                for reference in dependency.pull_request_references
            )
        )

    def dependencies_of(self, *, item: Item) -> list[Dependency]:
        """
        Resolve one item's whole ``depends_on``.

        :param item: The depending item.
        :return: One dependency per entry, in the order the manifest wrote them.
        """
        return [self.resolve(dependency_identifier=entry) for entry in item.depends_on]

    def dependencies_are_ready(self, *, item: Item) -> bool:
        """
        :param item: The depending item.
        :return: Whether every dependency of the item is ready to build on; true for an
            item with none.
        """
        return all(
            dependency.is_ready_to_unblock_dependents()
            for dependency in self.dependencies_of(item=item)
        )

    def is_ready_to_start(self, *, item: Item) -> bool:
        """
        :param item: The item to start.
        :return: Whether the item is free to start and has only dependencies that are
            ready to build on.
        """
        return item.is_free_to_start and self.dependencies_are_ready(item=item)

    def is_held_only_by_blockers(self, *, item: Item) -> bool:
        """
        :param item: The item that may be held.
        :return: Whether the item is blocked and has only dependencies that are ready to
            build on.
        """
        return item.is_blocked and self.dependencies_are_ready(item=item)

    def handover_waited_on(self, *, item: Item) -> HandoverRecord | None:
        """
        :param item: The depending item.
        :return: The handover of the first dependency of the item that is not ready and
            was handed over to someone else, ``None`` when no such dependency holds it.
        """
        return next(
            (
                dependency.set_aside
                for dependency in self.dependencies_of(item=item)
                if isinstance(dependency.set_aside, HandoverRecord)
                and not dependency.is_ready_to_unblock_dependents()
            ),
            None,
        )

    def classify_live_states(
        self,
        *,
        live_pull_requests: LivePullRequests,
    ) -> None:
        """
        Fill in the live GitHub state and the pull request of every item some entry here
        names, each against its own plan's repository.

        :param live_pull_requests: What was read of the plans' repositories.
        """
        for dependency in self.dependencies_by_reference.values():
            dependency.classify_live_state(live_pull_requests=live_pull_requests)
