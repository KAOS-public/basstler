"""
Which items of a repository's plans wait on which: what an item's leverage is counted
from.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

import rustworkx

from basstler.plan.dependencies import (
    Dependency,
    DependencyResolver,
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
    Each item as a node holding it, with an edge from an item to each item it depends
    on.
    """

    node_indices_by_reference: dict[ItemReference, int] = field(default_factory=dict)
    """
    Each node's index in :attr:`graph`, by the reference naming its item and plan.
    """

    set_aside_node_indices: set[int] = field(default_factory=set)
    """
    The indices of the nodes whose item is set aside.
    """

    dependencies_by_node_index: dict[int, list[Dependency]] = field(
        default_factory=dict
    )
    """
    What each item depends on, one dependency per entry of its ``depends_on``, by its
    node's index in :attr:`graph`.
    """

    @classmethod
    def from_plans(cls, *, plans: Iterable[DependencyResolver]) -> DependentItems:
        """
        :param plans: Each plan of one repository with its dependencies resolved, its
            items holding their live state.
        :return: The graph over all of their items.
        """
        dependents = cls()
        plans = tuple(plans)
        for resolver in plans:
            for item in resolver.plan.items:
                index = dependents._node_index_of(plan=resolver.plan, item=item)
                if resolver.plan.set_aside_of(item=item) is not None:
                    dependents.set_aside_node_indices.add(index)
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
            self.graph, self._node_index_of(plan=plan, item=item)
        )
        return sum(self._is_committed(node_index=index) for index in waiting)

    def count_items_freed_by(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of a plan the graph was built from.
        :return: How many items not started yet can start only once it lands: it is not
            ready to build on, all else they depend on is, and no blocker holds them.
        """
        if item.is_ready_to_unblock_dependents():
            return 0
        landed = ItemReference(item_identifier=item.identifier, plan_id=plan.id)
        waiting = set(
            self.graph.predecessor_indices(self._node_index_of(plan=plan, item=item))
        )
        return sum(
            self._is_committed(node_index=index)
            and self.graph[index].is_yet_to_start
            and not self.graph[index].is_blocked
            and all(
                dependency.is_ready_once_landed(landed=landed)
                for dependency in self.dependencies_by_node_index[index]
            )
            for index in waiting
        )

    def _is_committed(self, *, node_index: int) -> bool:
        """
        :param node_index: The index of an item's node.
        :return: Whether the item is still to be done and not set aside.
        """
        return (
            not self.graph[node_index].is_effectively_done()
            and node_index not in self.set_aside_node_indices
        )

    def _add_dependencies_of(self, *, item: Item, resolver: DependencyResolver) -> None:
        """
        Record what one item depends on, and an edge from it to each item its
        ``depends_on`` names, every item of a plan it depends on as a whole included.

        :param item: An item whose node the graph holds.
        :param resolver: The item's plan with its dependencies resolved.
        """
        item_index = self._node_index_of(plan=resolver.plan, item=item)
        dependencies = resolver.dependencies_of(item=item)
        self.dependencies_by_node_index[item_index] = dependencies
        for dependency in dependencies:
            for item_dependency in dependency.item_dependencies:
                depended_on_index = self._node_index_of(
                    plan=item_dependency.plan, item=item_dependency.item
                )
                self.graph.add_edge(item_index, depended_on_index, None)

    def _node_index_of(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of that plan.
        :return: The index of the item's node, added when the item is new to the graph.
        """
        reference = ItemReference(item_identifier=item.identifier, plan_id=plan.id)
        if reference not in self.node_indices_by_reference:
            self.node_indices_by_reference[reference] = self.graph.add_node(item)
        return self.node_indices_by_reference[reference]
