"""
The items a plan leaves depending on a deferred item, which never unblocks them.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from basstler.github.repository import Repository
from basstler.plan.dependencies import (
    DependencyReference,
    DependencyResolver,
    ItemReference,
    PlanDirectory,
    PlanReference,
)
from basstler.plan.structure import Item, Plan

# %% one item depending on a deferred item


@dataclass(frozen=True, kw_only=True)
class DeferredDependency:
    """
    An item depending on a deferred item, with what the deferred item depends on, so the
    owner can decide whether the item should depend on that instead.
    """

    dependent: DependencyReference
    """
    The depending item, as ``<plan-id>/<item-id>``.
    """

    deferred: DependencyReference
    """
    The deferred item it depends on, as ``<plan-id>/<item-id>``.
    """

    deferred_dependencies: tuple[DependencyReference, ...]
    """
    The deferred item's own dependencies, each as ``<plan-id>/<item-id>``.
    """

    @classmethod
    def from_deferred_item(
        cls,
        *,
        dependent: DependencyReference,
        deferred_item: Item,
        plan: Plan,
        notes_repository: Repository | None = None,
    ) -> DeferredDependency:
        """
        :param dependent: The depending item, as ``<plan-id>/<item-id>``.
        :param deferred_item: The deferred item it depends on.
        :param plan: The plan holding the deferred item.
        :param notes_repository: The repository whose notes hold *plan*, ``None`` for
            the dependent's.
        :return: The pair.
        """
        return cls(
            dependent=dependent,
            deferred=ItemReference(
                item_identifier=deferred_item.identifier,
                plan_id=plan.id,
                notes_repository=notes_repository,
            ),
            deferred_dependencies=tuple(
                DependencyReference.from_text(text=entry)
                .qualified_in(plan_id=plan.id)
                .in_notes_of(notes_repository=notes_repository)
                for entry in deferred_item.depends_on
            ),
        )

    @property
    def text(self) -> str:
        """
        The pair as one line, each item but the dependent named as the dependent's
        manifest writes it.
        """
        dependent_plan_id = self.dependent.plan_id
        deferred_dependencies = ", ".join(
            reference.written_in(plan_id=dependent_plan_id).text
            for reference in self.deferred_dependencies
        )
        return (
            f"{self.dependent.text} depends on "
            f"{self.deferred.written_in(plan_id=dependent_plan_id).text}, which is deferred and "
            f"depends on {deferred_dependencies or 'nothing'}"
        )


# %% the report


@dataclass(kw_only=True)
class DeferredDependencyReport:
    """
    The items depending on a deferred item that a plan leaves: its own, and those of
    other plans that depend on its deferred items.
    """

    plan: Plan
    """
    The plan reported on.
    """

    plan_directory: PlanDirectory | None = None
    """
    The other plans, or ``None`` to report only the plan's own items.
    """

    @cached_property
    def deferred_dependencies(self) -> list[DeferredDependency]:
        """
        Every pair: the plan's own items in manifest order, then other plans' items.
        """
        return [*self.dependents_in_plan, *self.dependents_in_other_plans]

    @property
    def dependents_in_plan(self) -> list[DeferredDependency]:
        """
        The plan's own items that depend on a deferred item of any plan, named alone or
        through a plan whose every item is deferred.
        """
        resolver = DependencyResolver(
            plan=self.plan, plan_directory=self.plan_directory
        )
        return [
            DeferredDependency.from_deferred_item(
                dependent=ItemReference(
                    item_identifier=item.identifier, plan_id=self.plan.id
                ),
                deferred_item=item_dependency.item,
                plan=item_dependency.plan,
                notes_repository=item_dependency.reference.notes_repository,
            )
            for item in self.plan.items
            for dependency in resolver.dependencies_of(item=item)
            if dependency.is_deferred
            for item_dependency in dependency.item_dependencies
        ]

    @property
    def dependents_in_other_plans(self) -> list[DeferredDependency]:
        """
        Other plans' items that depend on a deferred item of the plan, or on the whole
        plan once it is deferred.
        """
        if self.plan_directory is None:
            return []
        return [
            DeferredDependency.from_deferred_item(
                dependent=DependencyReference.from_text(text=dependent),
                deferred_item=item,
                plan=self.plan,
            )
            for item in self.plan.items
            if item.is_deferred
            for reference in self.references_waiting_on(deferred_item=item)
            for dependent in self.plan_directory.items_naming(
                reference_text=reference.text
            )
        ]

    def references_waiting_on(
        self, *, deferred_item: Item
    ) -> list[DependencyReference]:
        """
        :param deferred_item: A deferred item of the plan.
        :return: The entries through which another plan's item waits on it: its own,
            and the whole plan's once every item of the plan is deferred.
        """
        item_reference = ItemReference(
            item_identifier=deferred_item.identifier, plan_id=self.plan.id
        )
        if not self.plan.is_deferred:
            return [item_reference]
        return [item_reference, PlanReference(plan_id=self.plan.id)]

    @property
    def text(self) -> str:
        """
        Why the pairs need the owner's decision, then one line per pair.
        """
        return "\n".join(
            [
                "These items depend on a deferred item, which never unblocks them. "
                "Decide whether each should depend on the deferred item's own "
                "dependencies instead; the save changed no depends_on:",
                *(f"- {pair.text}" for pair in self.deferred_dependencies),
            ]
        )
