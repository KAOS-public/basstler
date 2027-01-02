"""
Checks a freshly loaded plan.yaml against the schema rules in plan-schema.md, reporting
every :class:`~basstler.plan.exceptions.ValidationProblem` it carries at once.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Any

from basstler.github.repository import Repository
from basstler.plan import dependencies, dependency_graph
from basstler.plan.exceptions import (
    DependencyCycle,
    DuplicateItemId,
    InvalidFocus,
    InvalidLandedItemCount,
    InvalidManifestRoot,
    InvalidSchemaVersion,
    ItemDependsOnOwnPlan,
    ItemWithoutIdentifier,
    MalformedDependencyReference,
    MalformedExperiment,
    MalformedHandoverRecord,
    MalformedRepositoryName,
    MissingPlanDirectory,
    PlanInAnotherRepository,
    PlanValidationError,
    RemovedItemStillNamed,
    SelfPlanReference,
    SharedBranch,
    UnknownDependency,
    UnknownDependencyPlan,
    UnknownWave,
    ValueNotText,
    ValidationProblem,
)
from basstler.plan.item_checks import (
    BlockersCheck,
    BranchCheck,
    DependsOnCheck,
    DifficultyCheck,
    ExperimentCheck,
    ExternalDependenciesCheck,
    ItemCheck,
    ItemFocusCheck,
    KindCheck,
    NewItemRequirementCheck,
    PullRequestNumberCheck,
    RecommendedModelCheck,
    RepositoryNameCheck,
    SizeCheck,
    SourcesCheck,
    StatusCheck,
    TextValueCheck,
    TrackCheck,
    VerdictCheck,
    VerdictMarkCheck,
)
from basstler.plan.manifest_shape import ManifestShape
from basstler.plan.model import HandoverRecord, ManifestKey, PlanItem, TextValue
from basstler.plan.validation_configuration import ValidationConfiguration

# %% the validator


@dataclass(kw_only=True)
class PlanValidator:
    """
    Checks one freshly loaded plan.yaml against the schema rules plan-create is required
    to produce manifests that pass.

    It reads the loaded content rather than a :class:`Plan`, so partially malformed
    input still yields every problem it carries.
    """

    manifest: Any
    """
    The plan.yaml content, as ``yaml.safe_load`` returned it.
    """

    plan_directory: dependencies.PlanDirectory | None = None
    """The other plans a ``depends_on`` entry may name, or ``None`` when only
    this plan's own items are available - in which case a cross-plan entry is
    a problem rather than a free pass."""

    checkout_repository: Repository | None = None
    """
    The repository the ``origin`` of the checkout saving the plan names, or ``None``
    when no save is being checked.
    """

    saved_item_identifiers: frozenset[str] | None = None
    """
    The items the plan's saved copy holds when a save is being checked, else ``None``.

    An item outside it is new and must carry a ``difficulty``.
    """

    configuration: ValidationConfiguration = field(
        default_factory=lambda: ValidationConfiguration()
    )
    """
    What the playbook configures about the rules; the default playbook's, unless the
    caller passes the playbook it runs.
    """

    @cached_property
    def item_checks(self) -> tuple[ItemCheck, ...]:
        """
        The rules each item follows, in the order their problems are reported.
        """
        return tuple(
            check(validator=self)
            for check in (
                BranchCheck,
                RepositoryNameCheck,
                TextValueCheck,
                PullRequestNumberCheck,
                TrackCheck,
                StatusCheck,
                DifficultyCheck,
                RecommendedModelCheck,
                KindCheck,
                ItemFocusCheck,
                SizeCheck,
                NewItemRequirementCheck,
                DependsOnCheck,
                ExternalDependenciesCheck,
                BlockersCheck,
                SourcesCheck,
                ExperimentCheck,
                VerdictMarkCheck,
                VerdictCheck,
            )
        )

    def validate(self) -> None:
        """
        Check every rule.

        :raises PlanValidationError: If any rule is violated, carrying every problem
            found.
        """
        problems = self.problems
        if problems:
            raise PlanValidationError(problems=problems)

    @property
    def cannot_be_read(self) -> bool:
        """
        Whether a value of the manifest's own keeps any plan from reading it; of use
        without a :attr:`plan_directory`.
        """
        return any(problem.prevents_reading for problem in self.problems)

    @property
    def problems(self) -> list[ValidationProblem]:
        """
        Every rule the manifest violates, empty when it passes validation.
        """
        if not isinstance(self.manifest, dict):
            return [InvalidManifestRoot(actual_value=self.manifest)]
        # Every other check reads the lists, and looks items up by their ids.
        unreadable = (
            ManifestShape(manifest=self.manifest).problems
            or self.item_identifier_kind_problems()
        )
        if unreadable:
            return unreadable
        return [
            *self.schema_version_problems(),
            *self.default_repository_problems(),
            *self.landed_item_count_problems(),
            *self.missing_identifier_problems(),
            *self.duplicate_identifier_problems(),
            *self.shared_branch_problems(),
            *self.removed_item_problems(),
            *self.plan_focus_problems(),
            *self.plan_experiment_problems(),
            *self.handover_record_problems(),
            *(
                problem
                for item in self.items
                for problem in self.item_problems(item=item)
            ),
            *self.cycle_problems(),
            *self.wave_problems(),
            *self.repository_problems(),
        ]

    @property
    def plan_id(self) -> Any:
        """
        The validated plan's own id.
        """
        return self.manifest.get(ManifestKey.IDENTIFIER.key)

    @property
    def items(self) -> list[dict[str, Any]]:
        """
        The manifest's items, as loaded.
        """
        return self.manifest.get(ManifestKey.ITEMS.key) or []

    @cached_property
    def item_identifiers(self) -> list[str]:
        """
        Every item's effective id, in manifest order, duplicates included.
        """
        return [self.identifier_of(item=item) for item in self.items]

    @cached_property
    def track_identifiers(self) -> set[str]:
        """
        Every declared track's id.
        """
        return {
            track[ManifestKey.IDENTIFIER.key]
            for track in self.manifest.get(ManifestKey.TRACKS.key, [])
        }

    @cached_property
    def wave_identifiers(self) -> set[str]:
        """
        Every declared wave's id.
        """
        return {
            wave[ManifestKey.IDENTIFIER.key]
            for wave in self.manifest.get(ManifestKey.WAVES.key, [])
        }

    def identifier_of(self, *, item: dict[str, Any]) -> str:
        """
        One item's effective id: its ``id``, else its ``branch``.

        :param item: The item, as loaded.
        """
        return item.get(ManifestKey.IDENTIFIER.key) or item.get(ManifestKey.BRANCH.key)

    def schema_version_problems(self) -> list[ValidationProblem]:
        """
        The problem with the manifest's ``schema_version``, if any.
        """
        schema_version = self.manifest.get(ManifestKey.SCHEMA_VERSION.key)
        if schema_version == InvalidSchemaVersion.supported_version:
            return []
        return [InvalidSchemaVersion(actual_value=schema_version)]

    def item_identifier_kind_problems(self) -> list[ValidationProblem]:
        """
        The items whose ``id`` the site build cannot take, each named by its title.
        """
        text_value = TextValue.IDENTIFIER
        return [
            ValueNotText(
                plan_identifier=self.plan_id,
                item_identifier=item.get(ManifestKey.TITLE.key),
                text_value=text_value,
                written=item[text_value.key.key],
            )
            for item in self.items
            if text_value.stops_the_build(written=item.get(text_value.key.key))
        ]

    def default_repository_problems(self) -> list[ValidationProblem]:
        """
        The problem of a ``default_repository`` that is missing or no ``owner/name``.
        """
        written = self.manifest.get(ManifestKey.DEFAULT_REPOSITORY.key)
        if isinstance(written, str) and Repository.is_full_name(text=written):
            return []
        return [self.default_repository_problem(written=written)]

    def default_repository_problem(self, *, written: Any) -> ValidationProblem:
        """
        :param written: A ``default_repository`` that names no repository.
        """
        text_value = TextValue.DEFAULT_REPOSITORY
        if text_value.stops_the_build(written=written):
            return ValueNotText(
                plan_identifier=self.plan_id,
                item_identifier=None,
                text_value=text_value,
                written=written,
            )
        return MalformedRepositoryName(
            plan_identifier=self.plan_id, item_identifier=None, written=written
        )

    def landed_item_count_problems(self) -> list[ValidationProblem]:
        """
        The problem with the manifest's ``landed_item_count``, if any.
        """
        landed_item_count = self.manifest.get(ManifestKey.LANDED_ITEM_COUNT.key, 0)
        if (
            isinstance(landed_item_count, int)
            and not isinstance(landed_item_count, bool)
            and landed_item_count >= 0
        ):
            return []
        return [InvalidLandedItemCount(actual_value=landed_item_count)]

    def missing_identifier_problems(self) -> list[ValidationProblem]:
        """
        One problem per item that has neither an id nor a branch.
        """
        return [
            ItemWithoutIdentifier(
                plan_identifier=self.plan_id,
                position=position,
                title=item.get(ManifestKey.TITLE.key),
            )
            for position, item in enumerate(self.items, start=1)
            if not self.identifier_of(item=item)
        ]

    def duplicate_identifier_problems(self) -> list[ValidationProblem]:
        """
        The problem of two items sharing an effective id, if any.
        """
        # A branch YAML read as a number identifies its item where there is no id.
        duplicate_identifiers = sorted(
            (
                identifier
                for identifier, count in Counter(self.item_identifiers).items()
                if identifier and count > 1
            ),
            key=str,
        )
        if not duplicate_identifiers:
            return []
        return [DuplicateItemId(duplicate_identifiers=duplicate_identifiers)]

    def shared_branch_problems(self) -> list[ValidationProblem]:
        """
        One problem per branch that more than one item names, counting the items of the
        other plans when they are available.
        """
        claiming_items: dict[str, list[str]] = {}
        for item in self.items:
            branch = item.get(ManifestKey.BRANCH.key)
            if isinstance(branch, str) and branch:
                claiming_items.setdefault(branch, []).append(
                    self.identifier_of(item=item)
                )
        references_by_branch = (
            self.plan_directory.references_by_branch if self.plan_directory else {}
        )
        problems: list[ValidationProblem] = []
        for branch, identifiers in claiming_items.items():
            other_plans_items = [
                reference.text
                for reference in references_by_branch.get(branch, [])
                if reference.plan_id != self.plan_id
            ]
            if len(identifiers) + len(other_plans_items) > 1:
                problems.append(
                    SharedBranch(
                        branch=branch, claiming_items=[*identifiers, *other_plans_items]
                    )
                )
        return problems

    def removed_item_problems(self) -> list[ValidationProblem]:
        """
        :return: A problem for each item the save removes that another plan's item
            still names; none when no save is being checked.
        """
        if self.saved_item_identifiers is None or self.plan_directory is None:
            return []
        problems: list[ValidationProblem] = []
        # Nothing can still name a saved item that had neither an id nor a branch. Another
        # plan names an item by text, whatever YAML read its branch as.
        removed_identifiers = set(map(str, filter(None, self.saved_item_identifiers)))
        removed_identifiers -= set(map(str, self.item_identifiers))
        for identifier in sorted(removed_identifiers):
            reference = dependencies.ItemReference(
                item_identifier=identifier, plan_id=self.plan_id
            ).text
            named_by = self.plan_directory.items_naming(reference_text=reference)
            if named_by:
                problems.append(
                    RemovedItemStillNamed(reference_text=reference, named_by=named_by)
                )
        return problems

    def is_new_item(self, *, item: dict[str, Any]) -> bool:
        """
        :param item: An item, as loaded.
        :return: Whether a save is being checked and the saved plan lacks that item.
        """
        return (
            self.saved_item_identifiers is not None
            and self.identifier_of(item=item) not in self.saved_item_identifiers
            and self.saved_item_of(item=item) is None
        )

    def saved_item_of(self, *, item: dict[str, Any]) -> dict[str, Any] | None:
        """
        :param item: An item, as loaded.
        :return: The same item in the plan's saved copy: the one with its effective id,
            else the one of its title whose id or branch YAML read as no text, if no
            other item has that title or that value is written the same. ``None`` if
            there is none.
        """
        saved = self.of_saved_copy
        if saved is None:
            return None
        identifier = self.identifier_of(item=item)
        for saved_item in saved.items:
            if self.identifier_of(item=saved_item) == identifier:
                return saved_item
        if not isinstance(identifier, str):
            return None
        return self.saved_namesake_of(item=item, saved=saved)

    def saved_namesake_of(
        self, *, item: dict[str, Any], saved: PlanValidator
    ) -> dict[str, Any] | None:
        """
        :param item: An item whose effective id is text, as loaded.
        :return: The saved item of its title whose id or branch YAML read as no text, if
            no other item has that title or that value is written the same.
        """
        written = {self.identifier_of(item=item), item.get(ManifestKey.BRANCH.key)}
        title = item.get(ManifestKey.TITLE.key)
        namesakes = saved.items_titled(title=title)
        is_only_one = len(namesakes) == len(self.items_titled(title=title)) == 1
        for namesake in namesakes:
            saved_identifier = self.identifier_of(item=namesake)
            if isinstance(saved_identifier, str) or saved_identifier is None:
                continue
            if is_only_one or str(saved_identifier) in written:
                return namesake
        return None

    def items_titled(self, *, title: Any) -> list[dict[str, Any]]:
        """
        :param title: An item's title, as loaded.
        :return: The manifest's items with that title.
        """
        return [item for item in self.items if item.get(ManifestKey.TITLE.key) == title]

    @cached_property
    def of_saved_copy(self) -> PlanValidator | None:
        """
        The validator of the plan as :attr:`plan_directory` holds it, ``None`` when it
        holds none.
        """
        if self.plan_directory is None or not isinstance(self.plan_id, str):
            return None
        saved = self.plan_directory.manifest(plan_id=self.plan_id)
        return None if saved is None else replace(self, manifest=saved.content)

    def item_problems(self, *, item: dict[str, Any]) -> list[ValidationProblem]:
        """
        Every problem one item carries, under each of :attr:`item_checks`.

        :param item: The item, as loaded.
        """
        item_identifier = self.identifier_of(item=item)
        return [
            problem
            for check in self.item_checks
            for problem in check.problems(item=item, item_identifier=item_identifier)
        ]

    def plan_focus_problems(self) -> list[ValidationProblem]:
        """
        :return: A problem for a plan ``focus`` that is no list of area names.
        """
        focus = self.manifest.get(ManifestKey.FOCUS.key)
        if focus is None:
            return []
        if isinstance(focus, list) and all(isinstance(entry, str) for entry in focus):
            return []
        return [InvalidFocus(value=focus, item_identifier=None)]

    def plan_experiment_problems(self) -> list[ValidationProblem]:
        """
        :return: A problem for a plan ``experiment`` that lists no questions.
        """
        experiment = self.manifest.get(ManifestKey.EXPERIMENT.key)
        if experiment is None:
            return []
        problem = MalformedExperiment.from_experiment(
            experiment=experiment, item_identifier=None
        )
        return [] if problem is None else [problem]

    def handover_record_problems(self) -> list[ValidationProblem]:
        """
        :return: A problem for a ``handed_over`` that is no :class:`HandoverRecord`.
        """
        handed_over = self.manifest.get(ManifestKey.HANDED_OVER.key)
        if handed_over is None or HandoverRecord.is_readable(content=handed_over):
            return []
        return [MalformedHandoverRecord(value=handed_over)]

    def names_experiment(self, *, entry: str) -> bool:
        """
        :param entry: A ``depends_on`` entry, as the manifest wrote it.
        :return: Whether it names an item or a plan marked as an experiment.
        """
        reference = dependencies.DependencyReference.from_text(text=entry)
        if not reference.names_another_plan:
            return any(
                self.identifier_of(item=item) == entry
                and MalformedExperiment.from_experiment(
                    experiment=item.get(ManifestKey.EXPERIMENT.key),
                    item_identifier=None,
                )
                is None
                for item in self.items
            )
        if self.plan_directory is None:
            return False
        return self.plan_directory.resolve(reference=reference).names_experiment

    def dependency_problem(
        self, *, item_identifier: str, entry: Any
    ) -> ValidationProblem | None:
        """
        Check one ``depends_on`` entry.

        :param item_identifier: The depending item's effective id.
        :param entry: The entry, exactly as the manifest wrote it.
        :return: The problem the entry carries, or ``None`` if it resolves.
        """
        if not isinstance(entry, str):
            return UnknownDependency(
                item_identifier=item_identifier, dependency_identifier=entry
            )
        reference = dependencies.DependencyReference.from_text(text=entry)
        if not reference.is_well_formed:
            return MalformedDependencyReference(
                item_identifier=item_identifier, dependency_identifier=entry
            )
        if reference.names_another_plan:
            return self.other_plan_problem(item_identifier=item_identifier, entry=entry)
        if entry in self.item_identifiers:
            return None
        return UnknownDependency(
            item_identifier=item_identifier, dependency_identifier=entry
        )

    def other_plan_problem(
        self, *, item_identifier: str, entry: str
    ) -> ValidationProblem | None:
        """
        :param entry: A well formed ``depends_on`` entry naming another plan.
        :return: The problem it carries, or ``None`` if it resolves.
        """
        reference = self.reference_read_here(entry=entry)
        if reference.plan_id == self.plan_id and not reference.names_another_repository:
            return self.own_plan_problem(item_identifier=item_identifier, entry=entry)
        if self.plan_directory is None:
            return MissingPlanDirectory(
                item_identifier=item_identifier, dependency_identifier=entry
            )
        resolved = self.plan_directory.resolve(reference=reference)
        if not isinstance(resolved, dependencies.UnresolvedDependency):
            return None
        if self.plan_directory.plan_named(reference=reference) is None:
            return UnknownDependencyPlan(
                item_identifier=item_identifier, dependency_identifier=entry
            )
        return UnknownDependency(
            item_identifier=item_identifier, dependency_identifier=entry
        )

    def reference_read_here(self, *, entry: str) -> dependencies.DependencyReference:
        """
        :return: The entry's reference, as :attr:`plan_directory`'s notes mean it.
        """
        reference = dependencies.DependencyReference.from_text(text=entry)
        if self.plan_directory is None:
            return reference
        return reference.relative_to(notes_repository=self.plan_directory.repository)

    def own_plan_problem(
        self, *, item_identifier: str, entry: str
    ) -> ValidationProblem:
        """
        :return: The problem of an entry naming the validated plan as another one.
        """
        reference = self.reference_read_here(entry=entry)
        if isinstance(reference, dependencies.PlanReference):
            return ItemDependsOnOwnPlan(
                item_identifier=item_identifier, dependency_identifier=entry
            )
        return SelfPlanReference(
            item_identifier=item_identifier, dependency_identifier=entry
        )

    def cycle_problems(self) -> list[ValidationProblem]:
        """
        The problem of a ``depends_on`` chain looping back on itself, if one reachable
        from this plan's items does.
        """
        # An item with no readable entry is still this plan's own, not one to look up.
        references_by_identifier = {
            self.identifier_of(item=item): [
                dependencies.DependencyReference.from_text(text=entry)
                for entry in PlanItem(content=item).dependency_entries
                if isinstance(entry, str)
            ]
            for item in self.items
        }
        cycle = dependency_graph.DependencyGraph.reachable_from(
            plan_id=self.plan_id,
            references_by_identifier=references_by_identifier,
            plan_directory=self.plan_directory,
        ).find_cycle()
        if cycle is None:
            return []
        return [DependencyCycle(cycle_identifiers=cycle)]

    def wave_problems(self) -> list[ValidationProblem]:
        """
        Every track whose ``wave`` names no declared wave.
        """
        return [
            UnknownWave(
                track_identifier=track[ManifestKey.IDENTIFIER.key],
                wave=track.get(ManifestKey.WAVE.key),
            )
            for track in self.manifest.get(ManifestKey.TRACKS.key, [])
            if track.get(ManifestKey.WAVE.key) not in self.wave_identifiers
        ]

    def repository_problems(self) -> list[ValidationProblem]:
        """
        The problem of the plan being saved from a checkout of another repository than
        the one its ``default_repository`` names, if it is.
        """
        default_repository = self.manifest.get(ManifestKey.DEFAULT_REPOSITORY.key)
        if (
            self.checkout_repository is None
            or not isinstance(default_repository, str)
            or not Repository.is_full_name(text=default_repository)
        ):
            return []
        repository = Repository.parse(text=default_repository)
        if repository == self.checkout_repository:
            return []
        return [
            PlanInAnotherRepository(
                plan_identifier=self.plan_id,
                default_repository=repository,
                checkout_repository=self.checkout_repository,
            )
        ]
