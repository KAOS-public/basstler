"""
Which items of a repository's plans wait on which: what an item's leverage is counted
from.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace

import rustworkx

from basstler.plan.dependencies import (
    Dependency,
    DependencyReference,
    DependencyResolver,
    ItemDependency,
    ItemReference,
)
from basstler.plan.structure import Item, Plan

# %% the dependents of an item


@dataclass(kw_only=True)
class DependentItems:
    """
    The ``depends_on`` graph over every plan of one repository, read from the side of
    the item depended on.
    """

    graph: rustworkx.PyDiGraph = field(default_factory=rustworkx.PyDiGraph)
    """
    Each item as a node holding the :class:`~basstler.plan.dependencies.Dependency` on
    it, with an edge from an item to each item it depends on.

    An entry naming no item to wait on, such as a mistyped one, is a node of its own.
    """

    node_indices_by_reference: dict[ItemReference, int] = field(default_factory=dict)
    """
    The index in :attr:`graph` of each item's node, by the reference naming the item and
    its plan.
    """

    itemless_node_indices_by_reference: dict[DependencyReference, int] = field(
        default_factory=dict
    )
    """
    The index in :attr:`graph` of the node of each entry naming no item to wait on.
    """

    @classmethod
    def from_plans(cls, *, plans: Iterable[DependencyResolver]) -> DependentItems:
        """
        :param plans: Each plan of one repository with its dependencies resolved, its
            items holding their live state.
        :return: The graph over all of their items.
        """
        dependents = cls()
        for resolver in plans:
            for item in resolver.plan.items:
                dependents._add_dependencies_of(item=item, resolver=resolver)
        return dependents

    def count_committed_items_waiting_on(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of a plan the graph was built from.
        :return: How many items still to be done depend on it, directly or through
            other items.
        """
        waiting = rustworkx.ancestors(
            self.graph,
            self._node_index_of(dependency=self._dependency_on(plan=plan, item=item)),
        )
        return sum(self._waits(node_index=index) for index in waiting)

    def count_items_freed_by(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of a plan the graph was built from.
        :return: How many items still to be done have nothing left to wait for once it
            lands.
        """
        dependency = self._dependency_on(plan=plan, item=item)
        return len(
            self.freed_node_indices(
                landing=frozenset({self._node_index_of(dependency=dependency)})
            )
        )

    def freed_node_indices(self, *, landing: frozenset[int]) -> frozenset[int]:
        """
        :param landing: The nodes of what lands together.
        :return: The nodes of the items still to be done that waited on it and are left
            with nothing to wait for, not even an answer their plan asks for.
        """
        waiting = {
            index
            for landing_index in landing
            for index in self.graph.predecessor_indices(landing_index)
        }
        return frozenset(
            index
            for index in waiting - landing
            if self._waits(node_index=index)
            and not self.graph[index].item.blockers
            and all(
                awaited in landing or self._has_landed(node_index=awaited)
                for awaited in self.graph.successor_indices(index)
            )
        )

    def _waits(self, *, node_index: int) -> bool:
        """
        :param node_index: The node of an item.
        :return: Whether the item is still to be done and not set aside.
        """
        return (
            not self._has_landed(node_index=node_index)
            and self.graph[node_index].set_aside is None
        )

    def _has_landed(self, *, node_index: int) -> bool:
        """
        :param node_index: A node.
        :return: Whether what it stands for is done; never for an entry naming nothing.
        """
        target = self.graph[node_index].target
        return target is not None and target.is_effectively_done()

    def _add_dependencies_of(self, *, item: Item, resolver: DependencyResolver) -> None:
        """
        Record an edge from one item to each item its ``depends_on`` names, or to the
        entry itself when it names no item to wait on.

        :param item: An item of the plan.
        :param resolver: The item's plan with its dependencies resolved.
        """
        item_index = self._node_index_of(
            dependency=self._dependency_on(plan=resolver.plan, item=item)
        )
        for dependency in resolver.dependencies_of(item=item):
            for awaited in self._awaited_through(
                dependency=dependency, plan=resolver.plan
            ):
                self.graph.add_edge(
                    item_index, self._node_index_of(dependency=awaited), None
                )

    @classmethod
    def _awaited_through(
        cls, *, dependency: Dependency, plan: Plan
    ) -> list[Dependency]:
        """
        :param dependency: What an entry names.
        :param plan: The plan writing the entry.
        :return: Each item it names - of a whole plan those that are not deferred, which
            is all a plan waits on to be done - or the entry itself when there is none.
        """
        awaited_items = [
            cls._dependency_on(plan=awaited.plan, item=awaited.item)
            for awaited in dependency.item_dependencies
            if isinstance(dependency, ItemDependency) or not awaited.is_deferred
        ]
        return awaited_items or [
            replace(
                dependency,
                reference=dependency.reference.qualified_in(plan_id=plan.id),
            )
        ]

    @staticmethod
    def _dependency_on(*, plan: Plan, item: Item) -> ItemDependency:
        """
        :param plan: The plan holding the item.
        :param item: An item of that plan.
        :return: The dependency on it, named as any plan may name it.
        """
        return ItemDependency(
            reference=ItemReference(item_identifier=item.identifier, plan_id=plan.id),
            item=item,
            plan=plan,
        )

    def _node_index_of(self, *, dependency: Dependency) -> int:
        """
        :param dependency: What an entry names, its reference naming its plan.
        :return: The index of its node, added when it is new to the graph.
        """
        indices = (
            self.node_indices_by_reference
            if isinstance(dependency, ItemDependency)
            else self.itemless_node_indices_by_reference
        )
        if dependency.reference not in indices:
            indices[dependency.reference] = self.graph.add_node(dependency)
        return indices[dependency.reference]
