"""
The work known on one day - open plan items and open pull requests - and what each step
of it waits on.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property

import rustworkx

from basstler.plan.dependencies import DependencyResolver, ItemReference
from basstler.plan.model import ItemStatus
from basstler.plan.structure import Item, Plan
from basstler.recommender.forecast.plan_history import PlanHistory
from basstler.recommender.forecast.pull_request_history import (
    PullRequestHistory,
    PullRequestLifetime,
)

# %% one step


@dataclass(frozen=True, kw_only=True)
class WorkStep:
    """
    Work that lands with one pull request: the plan items it carries, or a pull request
    no plan names.
    """

    items: tuple[ItemReference, ...]
    """
    The plan items it carries, none for a pull request no plan names.
    """

    title: str
    """
    What the work is.
    """

    pull_request: PullRequestLifetime | None = None
    """
    Its open pull request, ``None`` while none is open.
    """

    known_since: date
    """
    The day it was first planned, or its pull request opened when no plan names it.
    """

    is_held: bool = False
    """
    Whether it waits on work that is set aside, so that it lands only after someone
    decides otherwise.
    """

    @property
    def name(self) -> str:
        """
        How the step is written in a report: its items, or its pull request.
        """
        return (
            ", ".join(item.text for item in self.items)
            or f"#{self.pull_request.number}"
        )

    @property
    def plan_ids(self) -> frozenset[str]:
        """
        The plans it moves on.
        """
        return frozenset(item.plan_id for item in self.items)

    @property
    def is_opened(self) -> bool:
        """
        Whether its pull request is open.
        """
        return self.pull_request is not None


# %% the steps and their order


@dataclass(frozen=True, kw_only=True)
class KnownWork:
    """
    Every step known on one day, each at a position after the steps it waits on.
    """

    day: date
    """
    The day whose first moment the work is looked at from.
    """

    steps: tuple[WorkStep, ...]
    """
    The steps not landed.
    """

    waits_on: tuple[tuple[int, ...], ...]
    """
    For each step, the positions of the steps that have to land before it.
    """

    set_aside_items: frozenset[ItemReference]
    """
    The items of the plans that are not worked on.
    """

    @cached_property
    def positions_by_item(self) -> dict[ItemReference, int]:
        """
        Where each plan item's step stands.
        """
        return {
            item: position
            for position, step in enumerate(self.steps)
            for item in step.items
        }

    @cached_property
    def positions_by_pull_request(self) -> dict[int, int]:
        """
        Where the step of each open pull request stands, by the pull request's number.
        """
        return {
            step.pull_request.number: position
            for position, step in enumerate(self.steps)
            if step.is_opened
        }

    @cached_property
    def positions_by_plan(self) -> dict[str, tuple[int, ...]]:
        """
        Where the steps of each plan stand, by the plan's id.
        """
        positions: dict[str, list[int]] = {}
        for position, step in enumerate(self.steps):
            for plan_id in step.plan_ids:
                positions.setdefault(plan_id, []).append(position)
        return {plan_id: tuple(found) for plan_id, found in positions.items()}

    @cached_property
    def positions_by_name(self) -> dict[str, tuple[int, ...]]:
        """
        Where the open steps of each plan and item stand, by ``<plan-id>`` and by
        ``<plan-id>/<item-id>``.
        """
        return self.positions_by_plan | {
            item.text: (position,) for item, position in self.positions_by_item.items()
        }

    @cached_property
    def waited_on_by(self) -> tuple[tuple[int, ...], ...]:
        """
        For each step, the positions of the steps waiting on it, directly or through
        others, earliest first.
        """
        waiting: list[set[int]] = [set() for _ in self.steps]
        for position in reversed(range(len(self.steps))):
            for needed in self.waits_on[position]:
                waiting[needed] |= {position} | waiting[position]
        return tuple(tuple(sorted(found)) for found in waiting)

    def has_settled(self, *, step: WorkStep) -> bool:
        """
        :param step: A step known on an earlier day.
        :return: Whether it had landed or been taken out of the plans by this day; one
            merely set aside has not, nor an item moved to another plan.
        """
        if not step.items:
            return step.pull_request.number not in self.positions_by_pull_request
        return self.unsettled_item_identifiers.isdisjoint(
            item.item_identifier for item in step.items
        )

    @cached_property
    def unsettled_item_identifiers(self) -> frozenset[str]:
        """
        The id of every item still to land, set aside or not.
        """
        return frozenset(
            item.item_identifier
            for item in (*self.positions_by_item, *self.set_aside_items)
        )


# %% putting the work together


@dataclass(kw_only=True)
class KnownWorkBuilder:
    """
    Collects one day's steps out of the plans and the pull requests known then.
    """

    day: date
    """
    The day whose first moment the work is looked at from.
    """

    plan_history: PlanHistory
    """
    The plans on past days, that day included.
    """

    pull_requests: PullRequestHistory
    """
    The pull requests as known on that day.
    """

    graph: rustworkx.PyDiGraph = field(default_factory=rustworkx.PyDiGraph)
    """
    The steps, with an edge from each step to every step waiting on it.
    """

    nodes_by_item: dict[ItemReference, int] = field(default_factory=dict)
    """
    The node of the step carrying each item collected so far.
    """

    nodes_by_pull_request: dict[int, int] = field(default_factory=dict)
    """
    The node of the step of each open pull request collected so far.
    """

    set_aside_items: set[ItemReference] = field(default_factory=set)
    """
    The items of the plans that are not worked on.
    """

    def build(self) -> KnownWork:
        """
        :return: The day's work.
        """
        resolvers = self.plan_history.days[self.day].resolvers
        for resolver in resolvers:
            for item in resolver.plan.items:
                self._add_item(plan=resolver.plan, item=item)
        for pull_request in self.pull_requests.open_pull_requests:
            self._node_of_pull_request(
                pull_request=pull_request, title=pull_request.title
            )
        for resolver in resolvers:
            for item in resolver.plan.items:
                self._add_waits_of(resolver=resolver, item=item)
        self._add_waits_on_base_branches()
        return self._in_landing_order()

    def _add_item(self, *, plan: Plan, item: Item) -> None:
        """
        Add an item's step unless the item landed, belongs to another repository or is
        not worked on.
        """
        reference = ItemReference(item_identifier=item.identifier, plan_id=plan.id)
        if str(plan.repository_of(item=item)) not in self.plan_history.repository_names:
            return
        if item.is_experiment or plan.set_aside_of(item=item) is not None:
            self.set_aside_items.add(reference)
            return
        pull_request = self._pull_request_of(item=item)
        if item.status is ItemStatus.DONE or (
            pull_request is not None and pull_request.merged_at is not None
        ):
            return
        if pull_request is None or not pull_request.is_open:
            node = self.graph.add_node(
                WorkStep(
                    items=(reference,),
                    title=item.title,
                    known_since=self.plan_history.first_saved_on[reference],
                )
            )
        else:
            node = self._node_of_pull_request(
                pull_request=pull_request, title=item.title
            )
            step = self.graph[node]
            self.graph[node] = replace(step, items=(*step.items, reference))
        self.nodes_by_item[reference] = node

    def _pull_request_of(self, *, item: Item) -> PullRequestLifetime | None:
        """
        :return: The pull request the item names, else the last one opened from its
            branch, ``None`` when it has none.
        """
        if item.pull_request_number is not None:
            return self.pull_requests.by_number.get(item.pull_request_number)
        return self.pull_requests.by_head_branch_name.get(item.branch)

    def _node_of_pull_request(
        self, *, pull_request: PullRequestLifetime, title: str
    ) -> int:
        """
        :return: The node of an open pull request's step, added with the given title
            when it is new.
        """
        if pull_request.number not in self.nodes_by_pull_request:
            self.nodes_by_pull_request[pull_request.number] = self.graph.add_node(
                WorkStep(
                    items=(),
                    title=title,
                    pull_request=pull_request,
                    known_since=pull_request.opened_on,
                )
            )
        return self.nodes_by_pull_request[pull_request.number]

    def _add_waits_of(self, *, resolver: DependencyResolver, item: Item) -> None:
        """
        Make an item's step wait on the step of each item it depends on, and hold it
        when one of those is set aside.
        """
        node = self.nodes_by_item.get(
            ItemReference(item_identifier=item.identifier, plan_id=resolver.plan.id)
        )
        if node is None:
            return
        for dependency in resolver.dependencies_of(item=item):
            for needed in dependency.item_dependencies:
                reference = ItemReference(
                    item_identifier=needed.item.identifier, plan_id=needed.plan.id
                )
                if reference in self.set_aside_items and not (
                    needed.item.is_effectively_done()
                ):
                    self._hold(node=node)
                if reference in self.nodes_by_item:
                    self._add_wait(node=node, needed=self.nodes_by_item[reference])

    def _hold(self, *, node: int) -> None:
        """
        Mark a step as waiting on work that is set aside.
        """
        self.graph[node] = replace(self.graph[node], is_held=True)

    def _add_waits_on_base_branches(self) -> None:
        """
        Make each open pull request wait on the open one whose branch it merges into.
        """
        for number, node in self.nodes_by_pull_request.items():
            base = self.pull_requests.by_head_branch_name.get(
                self.pull_requests.by_number[number].base_branch_name
            )
            if base is not None and base.is_open:
                self._add_wait(
                    node=node, needed=self.nodes_by_pull_request[base.number]
                )

    def _add_wait(self, *, node: int, needed: int) -> None:
        """
        Make one step wait on another, unless that one already waits on it.
        """
        if node == needed or rustworkx.has_path(self.graph, node, needed):
            return
        self.graph.add_edge(needed, node, None)

    def _in_landing_order(self) -> KnownWork:
        """
        :return: The collected steps, each after the ones it waits on; a step waiting on
            a held one is held too.
        """
        order = list(rustworkx.topological_sort(self.graph))
        positions = {node: position for position, node in enumerate(order)}
        steps: list[WorkStep] = []
        for node in order:
            if self._waits_on_held(steps=steps, positions=positions, node=node):
                self._hold(node=node)
            steps.append(self.graph[node])
        return KnownWork(
            day=self.day,
            steps=tuple(steps),
            waits_on=tuple(
                tuple(sorted(positions[needed] for needed in self._needed_by(node)))
                for node in order
            ),
            set_aside_items=frozenset(self.set_aside_items),
        )

    def _needed_by(self, node: int) -> Iterable[int]:
        """
        :return: The nodes of the steps one step waits on.
        """
        return self.graph.predecessor_indices(node)

    def _waits_on_held(
        self, *, steps: list[WorkStep], positions: dict[int, int], node: int
    ) -> bool:
        """
        :return: Whether a step waits on one already placed that is held.
        """
        return any(steps[positions[needed]].is_held for needed in self._needed_by(node))
