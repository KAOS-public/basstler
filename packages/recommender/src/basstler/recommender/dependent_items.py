"""
Which items of a repository's plans wait on which: what an item's leverage is counted
from.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import permutations

import rustworkx

from basstler.github.repository import PullRequestReference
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
    Which items of every plan of one repository wait on which, by their ``depends_on``
    and by their stacked pull requests, read from the side of the item waited on.
    """

    graph: rustworkx.PyDiGraph = field(default_factory=rustworkx.PyDiGraph)
    """
    Each item as a node holding it, with an edge from an item to each item it depends on
    or whose open pull request its own is stacked on.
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

    base_indices_by_node_index: dict[int, int] = field(default_factory=dict)
    """
    The node of the item whose open pull request each stacked item's own merges into.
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
                dependents._node_index_of(plan=resolver.plan, item=item)
        for resolver in plans:
            for item in resolver.plan.items:
                dependents._add_dependencies_of(item=item, resolver=resolver)
        dependents._add_stacked_pull_requests()
        return dependents

    def count_committed_items_waiting_on(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of a plan the graph was built from.
        :return: How many items still to be done depend on it or are stacked on its open
            pull request, directly or through other items.
        """
        waiting = rustworkx.ancestors(
            self.graph, self._node_index_of(plan=plan, item=item)
        )
        return sum(self._is_committed(node_index=index) for index in waiting)

    def pull_requests_under(
        self, *, plan: Plan, item: Item
    ) -> frozenset[PullRequestReference]:
        """
        :param plan: The plan holding the item.
        :param item: An item of a plan the graph was built from.
        :return: Each open pull request the item's own is stacked on, directly or
            through others.
        """
        indices: set[int] = set()
        index = self._node_index_of(plan=plan, item=item)
        while (
            index := self.base_indices_by_node_index.get(index)
        ) is not None and index not in indices:
            indices.add(index)
        return frozenset(
            self.graph[base_index].pull_request_reference for base_index in indices
        )

    def count_items_freed_by(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of a plan the graph was built from.
        :return: How many items free to start wait on it alone: it is not ready to build
            on, and all else they depend on is.
        """
        if item.is_ready_to_unblock_dependents():
            return 0
        landed = ItemReference(item_identifier=item.identifier, plan_id=plan.id)
        waiting = set(
            self.graph.predecessor_indices(self._node_index_of(plan=plan, item=item))
        )
        return sum(
            self._is_committed(node_index=index)
            and self.graph[index].is_free_to_start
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

    def _add_stacked_pull_requests(self) -> None:
        """
        Record an edge from each item to the item its open pull request is stacked on.
        """
        open_indices = [
            index
            for index in self.graph.node_indices()
            if self.graph[index].has_open_pull_request
        ]
        for stacked_index, base_index in permutations(open_indices, 2):
            if self.graph[stacked_index].is_stacked_on(base=self.graph[base_index]):
                self.graph.add_edge(stacked_index, base_index, None)
                self.base_indices_by_node_index[stacked_index] = base_index

    def _node_index_of(self, *, plan: Plan, item: Item) -> int:
        """
        :param plan: The plan holding the item.
        :param item: An item of that plan.
        :return: The index of the item's node, added when the item is new to the graph.
        """
        reference = ItemReference(item_identifier=item.identifier, plan_id=plan.id)
        if reference not in self.node_indices_by_reference:
            index = self.graph.add_node(item)
            self.node_indices_by_reference[reference] = index
            if plan.set_aside_of(item=item) is not None:
                self.set_aside_node_indices.add(index)
        return self.node_indices_by_reference[reference]
