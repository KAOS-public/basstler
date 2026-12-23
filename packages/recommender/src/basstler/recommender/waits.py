"""
The waits of every open item of every plan, followed to their ends.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property

import rustworkx

from basstler.plan.dependencies import (
    Dependency,
    DependencyResolver,
    ItemDependency,
    PlanDirectory,
)
from basstler.recommender.dependent_items import DependentItems
from basstler.recommender.review_queue import ReviewQueue
from basstler.recommender.wait_end import WaitEnd, WaitEndKind
from basstler.recommender.work_activity import WorkActivity

# %% an item a session could begin


@dataclass(frozen=True, kw_only=True)
class BuildableItem:
    """
    A held item nobody began, whose every dependency still to land holds finished work
    on a branch to build on.
    """

    dependency: ItemDependency
    """
    The item.
    """

    branch_names: tuple[str, ...]
    """
    The branches it would build on.
    """

    conflicting_branch_names: tuple[str, ...]
    """
    Those of :attr:`branch_names` that do not merge into the default branch.
    """

    @property
    def name(self) -> str:
        """
        The item as ``<plan-id>/<item-id>``.
        """
        return self.dependency.reference.text


# %% the waits


@dataclass(frozen=True, kw_only=True)
class Waits:
    """
    What the items of :class:`~basstler.recommender.dependent_items.DependentItems` wait
    on, landed work left out.
    """

    dependent_items: DependentItems
    """
    Which items depend on which, their live states classified.
    """

    activity: WorkActivity
    """
    What decides the state an end is in.
    """

    @classmethod
    def read(cls, *, plan_directory: PlanDirectory, activity: WorkActivity) -> Waits:
        """
        :param plan_directory: Every plan.
        :param activity: What was read of their items' pull requests and branches.
        :return: The waits of their items, once each item's live state is filled in.
        """
        resolvers = [
            DependencyResolver(plan=plan, plan_directory=plan_directory)
            for plan in plan_directory.every_plan()
        ]
        for resolver in resolvers:
            resolver.classify_live_states(
                live_pull_requests=activity.live_pull_requests
            )
        return cls(
            dependent_items=DependentItems.from_plans(plans=resolvers),
            activity=activity,
        )

    @cached_property
    def graph(self) -> rustworkx.PyDiGraph:
        """
        :attr:`DependentItems.graph` without what has landed, and without what an end
        that lasts whatever lands depends on; its node indices stay the same.
        """
        graph = self.dependent_items.graph.copy()
        for index in graph.node_indices():
            target = graph[index].target
            if target is not None and target.is_effectively_done():
                graph.remove_node(index)
            elif self.kinds[index].holds_whatever_it_waits_on:
                graph.remove_edges_from(
                    [(index, awaited) for awaited in graph.successor_indices(index)]
                )
        return graph

    @cached_property
    def kinds(self) -> dict[int, WaitEndKind]:
        """
        The kind of end each node still to land would be once nothing else holds it, by
        its index.
        """
        graph = self.dependent_items.graph
        return {
            index: self.activity.kind_of(dependency=graph[index])
            for index in graph.node_indices()
            if graph[index].target is None
            or not graph[index].target.is_effectively_done()
        }

    def name_of(self, *, node_index: int) -> str:
        """
        :param node_index: A node.
        :return: What it is as a ``depends_on`` entry names it from another plan.
        """
        return self.graph[node_index].reference.text

    # %% the open items

    @cached_property
    def open_node_indices(self) -> frozenset[int]:
        """
        The nodes of the followed items that have not landed and are not set aside.
        """
        return frozenset(
            index
            for index in self.graph.node_indices()
            if isinstance(dependency := self.graph[index], ItemDependency)
            and dependency.set_aside is None
            and self.activity.is_followed(dependency=dependency)
        )

    @cached_property
    def open_items(self) -> frozenset[str]:
        """
        The names of the items of :attr:`open_node_indices`.
        """
        return self.names_of(node_indices=self.open_node_indices)

    def names_of(self, *, node_indices: frozenset[int]) -> frozenset[str]:
        """
        :param node_indices: Some nodes.
        :return: The name of each.
        """
        return frozenset(self.name_of(node_index=index) for index in node_indices)

    @cached_property
    def held_items(self) -> frozenset[str]:
        """
        The open items that wait on something.
        """
        return self.names_of(node_indices=frozenset(self.end_counts))

    @cached_property
    def end_counts(self) -> Counter[int]:
        """
        How many ends the item at each node waits on.
        """
        return Counter(
            index for held in self.held_nodes_by_end.values() for index in held
        )

    # %% the ends

    @cached_property
    def held_nodes_by_end(self) -> dict[frozenset[int], frozenset[int]]:
        """
        The nodes of the open items each end holds, by the end's own nodes.
        """
        held = {}
        for component in rustworkx.strongly_connected_components(self.graph):
            members = frozenset(component)
            is_circle = self.is_circle(members=members)
            if not is_circle and not self.is_end(node_index=component[0]):
                continue
            waiting = rustworkx.ancestors(self.graph, component[0])
            held[members] = self.open_node_indices & (
                waiting | members if is_circle else waiting - members
            )
        return held

    def is_circle(self, *, members: frozenset[int]) -> bool:
        """
        :param members: Nodes that all reach each other.
        :return: Whether they wait on themselves.
        """
        [first, *others] = members
        return bool(others) or self.graph.has_edge(first, first)

    def is_end(self, *, node_index: int) -> bool:
        """
        :param node_index: A node outside every circle.
        :return: Whether it waits on nothing, or on an answer besides what it waits on.
        """
        return (
            self.graph.out_degree(node_index) == 0
            or self.kinds[node_index] is WaitEndKind.AWAITING_ANSWER
        )

    def ends(self) -> list[WaitEnd]:
        """
        :return: Every end holding an open item: the one freeing the most first, then
            the one holding the most.
        """
        ends = [
            self.build_end(members=members, held=held)
            for members, held in self.held_nodes_by_end.items()
            if held
        ]
        return sorted(
            ends,
            key=lambda end: (-len(end.freed_items), -len(end.held_items), end.names),
        )

    def build_end(self, *, members: frozenset[int], held: frozenset[int]) -> WaitEnd:
        """
        :param members: The end's nodes.
        :param held: The nodes of the open items it holds.
        :return: The end.
        """
        in_name_order = sorted(
            members, key=lambda index: self.name_of(node_index=index)
        )
        dependencies = tuple(self.graph[index] for index in in_name_order)
        naming = {
            waiting
            for index in members
            for waiting in self.graph.predecessor_indices(index)
        }
        return WaitEnd(
            kind=(
                WaitEndKind.CIRCLE
                if self.is_circle(members=members)
                else self.kinds[in_name_order[0]]
            ),
            dependencies=dependencies,
            held_items=self.names_of(node_indices=held),
            items_held_by_it_alone=self.names_of(
                node_indices=frozenset(
                    index for index in held if self.end_counts[index] == 1
                )
            ),
            freed_items=self.names_of(
                node_indices=self.freed_nodes(members=members, held=held)
            ),
            direct_dependents=tuple(
                sorted(self.names_of(node_indices=held.intersection(naming)))
            ),
            conflicts_with_base=any(map(self.conflicts, dependencies)),
        )

    def freed_nodes(
        self, *, members: frozenset[int], held: frozenset[int]
    ) -> frozenset[int]:
        """
        :param members: The end's nodes.
        :param held: The nodes of the open items it holds.
        :return: Those of them left with nothing to wait for once the end lands, not
            even an answer.
        """
        return frozenset(
            index
            for index in held - members
            if members.issuperset(self.graph.successor_indices(index))
            and self.kinds[index] is not WaitEndKind.AWAITING_ANSWER
        )

    def conflicts(self, dependency: Dependency) -> bool:
        """
        :param dependency: Something waited on.
        :return: Whether it is an item whose open pull request conflicts with its base.
        """
        return (
            isinstance(dependency, ItemDependency)
            and self.activity.is_followed(dependency=dependency)
            and dependency.item.has_open_pull_request
            and self.activity.conflicts(dependency=dependency)
        )

    def review_queue(self, *, awaiting_review_limit: int | None) -> ReviewQueue:
        """
        :param awaiting_review_limit: The most the owner's policy allows to wait, if
            any.
        :return: The pull requests of open items left for review, held ones included.
        """
        return ReviewQueue(
            awaiting_review_count=sum(
                self.kinds[index] is WaitEndKind.AWAITING_REVIEW
                for index in self.open_node_indices
            ),
            awaiting_review_limit=awaiting_review_limit,
        )

    # %% what a session could begin

    def buildable_items(self) -> list[BuildableItem]:
        """
        :return: The held items a session could begin on branches that have not landed,
            by name: nobody began them, and no question holds them.
        """
        buildable = [
            BuildableItem(
                dependency=self.graph[index],
                branch_names=tuple(
                    sorted(
                        awaited.item.branch for awaited in self.graph.successors(index)
                    )
                ),
                conflicting_branch_names=tuple(
                    sorted(
                        awaited.item.branch
                        for awaited in self.graph.successors(index)
                        if self.activity.conflicts_with_default_branch(
                            dependency=awaited
                        )
                    )
                ),
            )
            for index in self.end_counts
            if self.kinds[index] is WaitEndKind.NOT_STARTED
            and all(
                self.activity.holds_finished_work(dependency=awaited)
                for awaited in self.graph.successors(index)
            )
        ]
        return sorted(buildable, key=lambda item: item.name)
