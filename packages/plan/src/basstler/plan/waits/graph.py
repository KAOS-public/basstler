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
    DependencyReference,
    DependencyResolver,
    ItemDependency,
    ItemReference,
    PlanDependency,
    PlanDirectory,
)
from basstler.plan.dependency_graph import DependencyGraph
from basstler.plan.waits.ends import WaitEnd, WaitEndKind
from basstler.plan.waits.work_activity import WorkActivity

# %% the graph


@dataclass(frozen=True, kw_only=True)
class WaitGraph:
    """
    Every open item with what it waits on; each node is what a ``depends_on`` entry
    names, keyed by that entry as ``<plan-id>/<item-id>``.
    """

    plan_directory: PlanDirectory
    """
    Every plan, its items' live states classified.
    """

    activity: WorkActivity
    """
    What decides the state an end is in.
    """

    @classmethod
    def read(cls, *, plan_directory: PlanDirectory, activity: WorkActivity) -> WaitGraph:
        """
        :param plan_directory: Every plan.
        :param activity: What was read of their items' pull requests and branches.
        :return: The waits of their items, once each item's live state is filled in.
        """
        for plan in plan_directory.every_plan():
            DependencyResolver(
                plan=plan, plan_directory=plan_directory
            ).classify_live_states(live_pull_requests=activity.live_pull_requests)
        return cls(plan_directory=plan_directory, activity=activity)

    @cached_property
    def dependencies(self) -> dict[str, Dependency]:
        """
        What each node names, by its key.
        """
        return {
            key: self.plan_directory.resolve(
                reference=DependencyReference.from_text(text=key)
            )
            for key in self.declared.node_indices_by_key
        }

    @cached_property
    def declared(self) -> DependencyGraph:
        """
        Every dependency the plans declare, landed ones included.
        """
        return DependencyGraph.reachable_from(
            plan_id=None,
            references_by_identifier={
                ItemReference(
                    plan_id=plan.id, item_identifier=item.identifier
                ).text: [
                    DependencyReference.from_text(text=entry).qualified_in(
                        plan_id=plan.id
                    )
                    for entry in item.depends_on
                ]
                for plan in self.plan_directory.every_plan()
                for item in plan.items
            },
            plan_directory=self.plan_directory,
        )

    @cached_property
    def waiting(self) -> rustworkx.PyDiGraph:
        """
        The part of :attr:`declared` that has not landed, without the edges a wait does
        not depend on: those of a node that holds whatever it waits on, and those from a
        plan to its deferred items.
        """
        graph = rustworkx.PyDiGraph()
        indices = {
            key: graph.add_node(key)
            for key, dependency in self.dependencies.items()
            if dependency.target is None or not dependency.target.is_effectively_done()
        }
        for waiting_index, awaited_index in self.declared.graph.edge_list():
            waiting = self.declared.graph[waiting_index]
            awaited = self.declared.graph[awaited_index]
            if waiting not in indices or awaited not in indices:
                continue
            if self.kinds[waiting].holds_whatever_it_waits_on or (
                isinstance(self.dependencies[waiting], PlanDependency)
                and self.dependencies[awaited].is_deferred
            ):
                continue
            graph.add_edge(indices[waiting], indices[awaited], None)
        return graph

    @cached_property
    def kinds(self) -> dict[str, WaitEndKind]:
        """
        The kind of end each node would be once nothing else holds it, by its key.
        """
        return {
            key: self.activity.kind_of(dependency=dependency)
            for key, dependency in self.dependencies.items()
        }

    # %% the open items

    @cached_property
    def open_items(self) -> frozenset[str]:
        """
        The followed items that have not landed and are not deferred.
        """
        return frozenset(
            key
            for key in self.waiting.nodes()
            if isinstance(dependency := self.dependencies[key], ItemDependency)
            and not dependency.is_deferred
            and self.activity.is_followed(dependency=dependency)
        )

    @cached_property
    def held_items(self) -> frozenset[str]:
        """
        The open items that wait on something.
        """
        return frozenset(self.end_counts)

    @cached_property
    def end_counts(self) -> Counter[str]:
        """
        How many ends each held item waits on.
        """
        return Counter(
            item for held in self.held_items_by_end.values() for item in held
        )

    # %% the ends

    @cached_property
    def held_items_by_end(self) -> dict[tuple[int, ...], frozenset[str]]:
        """
        The open items each end holds, by the end's node indices in :attr:`waiting`.
        """
        held = {}
        for component in rustworkx.strongly_connected_components(self.waiting):
            members = tuple(sorted(component))
            is_circle = self.is_circle(members=members)
            if not is_circle and not self.is_end(node_index=members[0]):
                continue
            waiting_indices = set(rustworkx.ancestors(self.waiting, members[0]))
            if is_circle:
                waiting_indices |= set(members)
            held[members] = self.open_items & {
                self.waiting[index] for index in waiting_indices
            }
        return held

    def is_circle(self, *, members: tuple[int, ...]) -> bool:
        """
        :param members: Nodes that all reach each other.
        :return: Whether they wait on themselves.
        """
        return len(members) > 1 or self.waiting.has_edge(members[0], members[0])

    def is_end(self, *, node_index: int) -> bool:
        """
        :param node_index: A node outside every circle.
        :return: Whether it waits on nothing, or on an answer besides what it waits on.
        """
        return (
            self.waiting.out_degree(node_index) == 0
            or self.kinds[self.waiting[node_index]] is WaitEndKind.AWAITING_ANSWER
        )

    def ends(self) -> list[WaitEnd]:
        """
        :return: Every end holding an open item, the one holding the most first.
        """
        ends = [
            self.build_end(members=members, held_items=held)
            for members, held in self.held_items_by_end.items()
            if held
        ]
        return sorted(
            ends,
            key=lambda end: (
                -len(end.held_items),
                -len(end.items_held_by_it_alone),
                end.names,
            ),
        )

    def build_end(
        self, *, members: tuple[int, ...], held_items: frozenset[str]
    ) -> WaitEnd:
        """
        :param members: The end's nodes.
        :param held_items: The open items it holds.
        :return: The end.
        """
        names = sorted(self.waiting[index] for index in members)
        return WaitEnd(
            kind=(
                WaitEndKind.CIRCLE
                if self.is_circle(members=members)
                else self.kinds[names[0]]
            ),
            dependencies=tuple(self.dependencies[name] for name in names),
            held_items=held_items,
            items_held_by_it_alone=frozenset(
                item for item in held_items if self.end_counts[item] == 1
            ),
            direct_dependents=tuple(
                sorted(
                    self.open_items.intersection(
                        waiting
                        for index in members
                        for waiting in self.items_naming(node_index=index)
                    )
                )
            ),
            conflicts_with_base=any(
                self.activity.conflicts(dependency=self.dependencies[name])
                for name in names
            ),
        )

    def items_naming(self, *, node_index: int) -> list[str]:
        """
        :param node_index: A node.
        :return: What waits on it directly, or on its whole plan.
        """
        return [
            item
            for waiting_index in self.waiting.predecessor_indices(node_index)
            for item in (
                self.waiting.predecessors(waiting_index)
                if isinstance(
                    self.dependencies[self.waiting[waiting_index]], PlanDependency
                )
                else [self.waiting[waiting_index]]
            )
        ]
