"""
The ``depends_on`` graph of a plan, in which a validation finds dependency cycles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import rustworkx

from basstler.plan import dependencies

# %% dependency cycles


@dataclass(kw_only=True)
class DependencyGraph:
    """
    The ``depends_on`` graph reachable from one plan's own items.

    Each node's key is written as that plan's manifest names it, prefixed
    ``<owner>/<name>:`` in another repository's notes. Only what the plan reaches is
    walked, so a cycle wholly inside some other plan is that plan's own to report.
    """

    plan_id: Any
    """
    The validated plan's own id.
    """

    plan_directory: dependencies.PlanDirectory | None = None
    """
    The plans a cross-plan reference resolves against.
    """

    graph: rustworkx.PyDiGraph = field(default_factory=rustworkx.PyDiGraph)
    """
    Every node reached so far, with an edge from each node to every entry it depends on.
    """

    node_indices_by_key: dict[str, int] = field(default_factory=dict)
    """
    Each node's index in :attr:`graph`, by its key.
    """

    walked_keys: set[str] = field(default_factory=set)
    """
    The keys of the nodes whose own edges are already recorded.
    """

    @classmethod
    def reachable_from(
        cls,
        *,
        plan_id: Any,
        references_by_identifier: dict[str, list[dependencies.DependencyReference]],
        plan_directory: dependencies.PlanDirectory | None,
    ) -> DependencyGraph:
        """
        Build the graph one plan's own items reach, the plan's items as given rather
        than as saved.

        :param plan_id: The validated plan's own id.
        :param references_by_identifier: Each of its items' parsed ``depends_on``.
        :param plan_directory: The plans a cross-plan reference resolves against.
        :return: The built graph.
        """
        graph = cls(plan_id=plan_id, plan_directory=plan_directory)
        located = {
            identifier: [
                reference.qualified_in(plan_id=plan_id) for reference in references
            ]
            for identifier, references in references_by_identifier.items()
        }
        for identifier, references in located.items():
            graph.record_node(node_key=identifier, references=references)
        for references in located.values():
            graph.walk_onward(references=references)
        return graph

    def find_cycle(self) -> list[str] | None:
        """
        Find one cycle in this graph, if any exists.

        :return: The cycle's node keys in order, starting from its earliest reached node
            and repeating it at the end, or ``None`` if the graph is acyclic.
        """
        found = next(iter(rustworkx.simple_cycles(self.graph)), None)
        if found is None:
            return None
        cycle = list(found)
        start = cycle.index(min(cycle))
        node_indices = [*cycle[start:], *cycle[:start], cycle[start]]
        return [self.graph[node_index] for node_index in node_indices]

    def record_node(
        self, *, node_key: str, references: list[dependencies.DependencyReference]
    ) -> None:
        """
        Record one node's edges.

        :param node_key: This node's key in the graph.
        :param references: What the node depends on, each reference naming its plan.
        """
        self.walked_keys.add(node_key)
        node_index = self.index_of(node_key=node_key)
        for reference in references:
            self.graph.add_edge(
                node_index,
                self.index_of(node_key=self.key_of(reference=reference)),
                None,
            )

    def walk_onward(
        self, *, references: list[dependencies.DependencyReference]
    ) -> None:
        """
        Record what each reference not walked yet names, and walk on from there.

        :param references: References naming their plan.
        """
        if self.plan_directory is None:
            return
        for reference in references:
            node_key = self.key_of(reference=reference)
            if node_key in self.walked_keys:
                continue
            onward = self.plan_directory.resolve(reference=reference).onward_references
            self.record_node(node_key=node_key, references=onward)
            self.walk_onward(references=onward)

    def key_of(self, *, reference: dependencies.DependencyReference) -> str:
        """
        :param reference: A reference naming its plan, and its repository when not the
            validated plan's.
        :return: The key of the node it names, as the validated plan's manifest writes it.
        """
        notes_repository = (
            self.plan_directory.repository if self.plan_directory is not None else None
        )
        return (
            reference.relative_to(notes_repository=notes_repository)
            .written_in(plan_id=self.plan_id)
            .text
        )

    def index_of(self, *, node_key: str) -> int:
        """
        The index of one node in :attr:`graph`, adding the node when it is reached for
        the first time.

        :param node_key: The node's key.
        """
        if node_key not in self.node_indices_by_key:
            self.node_indices_by_key[node_key] = self.graph.add_node(node_key)
        return self.node_indices_by_key[node_key]
