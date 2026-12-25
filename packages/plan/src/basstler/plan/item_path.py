"""
The path to a plan item: every unfinished step before it, in order, and what each waits
for.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import rustworkx

from basstler.github.pull_request_source import PullRequestSource
from basstler.github.pull_request_state import LiveState
from basstler.plan.dependencies import (
    Dependency,
    DependencyReference,
    ItemDependency,
    PlanDependency,
    PlanDirectory,
    UnresolvedDependency,
    UnverifiedDependency,
)
from basstler.plan.dependency_graph import DependencyGraph
from basstler.plan.exceptions import (
    DependencyCycle,
    PlanValidationError,
    UnknownPathTargetError,
)
from basstler.plan.model import ItemStatus

# %% what a path cannot know


class PathGapReason(StrEnum):
    """
    Why a dependency names no item, so that steps may be missing from a path.
    """

    NOT_FOUND = (
        "no plan here holds it: it may have landed and been removed, belong to a plan "
        "that was not handed over, or be misspelt"
    )
    """
    The notes were read, and hold no such plan or item.
    """

    NOTES_UNREADABLE = "the notes of its repository could not be read"
    """
    The item is kept in another repository's notes, which cannot be read.
    """

    PLAN_WITHOUT_ITEMS = "that plan holds no item"
    """
    A whole plan is named, whose items are not written down.
    """

    @classmethod
    def explaining(cls, *, dependency: Dependency) -> PathGapReason:
        """
        :param dependency: A dependency that names no item.
        :return: Why it names none.
        """
        match dependency:
            case UnverifiedDependency():
                return cls.NOTES_UNREADABLE
            case PlanDependency():
                return cls.PLAN_WITHOUT_ITEMS
            case _:
                return cls.NOT_FOUND


# %% the path


@dataclass(frozen=True, kw_only=True)
class PathStep:
    """
    One item on a path.
    """

    dependency: ItemDependency
    """
    The item, its live state read.
    """

    waits_for: tuple[Dependency, ...]
    """
    What it stacks on directly that is neither done, merged nor out of draft.
    """

    @classmethod
    def from_item(
        cls, *, item: ItemDependency, plan_directory: PlanDirectory
    ) -> PathStep:
        """
        :param item: The item, the live state of all it depends on read.
        :param plan_directory: The plans its dependencies are read from.
        :return: The item as a step, waiting for work left out of a handover too.
        """
        dependencies = [
            plan_directory.resolve(reference=reference)
            for reference in item.onward_references
        ] + [
            UnresolvedDependency(
                reference=DependencyReference.from_text(text=external.reference)
            )
            for external in item.item.external_dependencies
            if external.status is not ItemStatus.DONE
        ]
        return cls(
            dependency=item,
            waits_for=tuple(
                dependency
                for dependency in dependencies
                if not dependency.is_ready_to_unblock_dependents()
            ),
        )

    @property
    def gaps(self) -> list[Dependency]:
        """
        What the step waits for that names no item, so that nothing before it is known.
        """
        return [awaited for awaited in self.waits_for if not awaited.item_dependencies]

    def render(self) -> str:
        """
        :return: The step's name, status and pull request, its title, what it waits for
            and the blockers its plan records.
        """
        item = self.dependency.item
        addresses = [
            reference.url for reference in self.dependency.pull_request_references
        ]
        awaited = ", ".join(dependency.reference.text for dependency in self.waits_for)
        lines = [
            f"{self.dependency.reference.text} ({item.status}; "
            f"{' '.join([*addresses, item.live_state.display_label])})",
            item.title,
            f"Waits for: {awaited or 'no other step'}",
            *(f"Blocked by: {blocker}" for blocker in item.blockers),
        ]
        if item.live_state in {
            LiveState.NOT_FOUND,
            LiveState.REPOSITORY_UNREADABLE,
            LiveState.NOT_CHECKED,
        }:
            lines.append("Its pull request was not read: it may already be finished.")
        return "\n   ".join(lines)


@dataclass(frozen=True, kw_only=True)
class ItemPath:
    """
    The steps to one item, each after everything it depends on.
    """

    target: DependencyReference
    """
    The item the path leads to.
    """

    steps: tuple[PathStep, ...]
    """
    Every item the target depends on, directly or not, then the target; finished ones
    too.
    """

    @classmethod
    def compute(
        cls,
        *,
        target: DependencyReference,
        plan_directory: PlanDirectory,
        pull_requests: PullRequestSource,
    ) -> ItemPath:
        """
        :param target: The item, naming its plan.
        :param plan_directory: The plans the steps are read from.
        :param pull_requests: Where the steps' live state is read from.
        :raises UnknownPathTargetError: If no readable plan holds the item.
        :raises PlanValidationError: If items before it wait for each other.
        :return: The path.
        """
        found = plan_directory.resolve(reference=target)
        if not found.item_dependencies:
            raise UnknownPathTargetError(
                target=target, reason=PathGapReason.explaining(dependency=found)
            )
        graph = DependencyGraph(plan_id=None, plan_directory=plan_directory)
        graph.walk_onward(references=[target])
        cycle = graph.find_cycle()
        if cycle is not None:
            raise PlanValidationError(
                problems=[DependencyCycle(cycle_identifiers=cycle)]
            )
        reached = [
            plan_directory.resolve(
                reference=DependencyReference.from_text(text=graph.graph[node_index])
            )
            for node_index in reversed(rustworkx.topological_sort(graph.graph))
        ]
        items = [item for item in reached if isinstance(item, ItemDependency)]
        live_pull_requests = pull_requests.live_pull_requests_of(
            references=[
                reference
                for item in items
                for reference in item.pull_request_references
            ]
        )
        for item in items:
            item.classify_live_state(live_pull_requests=live_pull_requests)
        return cls(
            target=target,
            steps=tuple(
                PathStep.from_item(item=item, plan_directory=plan_directory)
                for item in items
            ),
        )

    @property
    def unfinished_steps(self) -> list[PathStep]:
        """
        The steps neither done nor merged, in order.
        """
        return [
            step
            for step in self.steps
            if not step.dependency.item.is_effectively_done()
        ]

    @property
    def is_complete(self) -> bool:
        """
        Whether everything the steps wait for is known, finished steps included.
        """
        return not any(step.gaps for step in self.steps)

    def render(self) -> str:
        """
        :return: The path as text: first where steps may be missing, then each
            unfinished step.
        """
        unfinished = self.unfinished_steps
        lines = [
            f"Steps left to {self.target.text}: {len(unfinished)}, with "
            f"{len(self.steps) - len(unfinished)} already finished",
            "A step waits for another until that is done, merged or out of draft.",
        ]
        if not self.is_complete:
            lines.append("This path is incomplete, steps may be missing from it:")
        lines.extend(
            f"- {step.dependency.reference.text} waits for {gap.reference.text}, but "
            f"{PathGapReason.explaining(dependency=gap)}."
            for step in self.steps
            for gap in step.gaps
        )
        lines.extend(
            f"\n{position}. {step.render()}"
            for position, step in enumerate(unfinished, start=1)
        )
        return "\n".join(lines)
