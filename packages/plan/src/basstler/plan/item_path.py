"""
The ``basstler plan-path`` command: the unfinished steps before a plan item, in order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from cyclopts import App

from basstler.github.pull_request_source import (
    GitHubPullRequestSource,
    PullRequestSource,
)
from basstler.github.pull_request_state import LiveState
from basstler.plan.dependencies import (
    Dependency,
    DependencyReference,
    ItemDependency,
    PlanDirectory,
)
from basstler.plan.exceptions import UnknownPathTargetError
from basstler.plan.item_bootstrap.documents import ProjectCheckout
from basstler.plan.item_bootstrap.exceptions import NotesBranchUnavailableError
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.plan.other_repository_plans import NotesBranchPlansReader
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% one step


@dataclass(frozen=True, kw_only=True)
class PathStep:
    """
    One unfinished item on a path.
    """

    dependency: ItemDependency
    """
    The item, its live state read.
    """

    waits_for: tuple[Dependency, ...]
    """
    What it depends on directly that is neither done, merged nor out of draft.
    """

    @property
    def uncertainties(self) -> list[str]:
        """
        Why steps before this one may be missing, or this one may be finished already.
        """
        item = self.dependency.item
        missing = [
            awaited.reference.text
            for awaited in self.waits_for
            if not awaited.item_dependencies
        ] + [
            external.reference
            for external in item.external_dependencies
            if external.status is not ItemStatus.DONE
        ]
        reasons = [f"{name} could not be found or read" for name in missing]
        if isinstance(handover := self.dependency.set_aside, HandoverRecord):
            reasons.append(f"{handover.label}, whose copy of the plan may differ")
        if item.live_state in {
            LiveState.NOT_FOUND,
            LiveState.REPOSITORY_UNREADABLE,
            LiveState.NOT_CHECKED,
        }:
            reasons.append("its pull request could not be read, it may be finished")
        elif item.live_state is LiveState.CLOSED_UNMERGED:
            reasons.append("its pull request was closed without merging")
        return reasons

    @property
    def can_start_now(self) -> bool:
        """
        Whether nobody has started the step and nothing known keeps it from starting.
        """
        item = self.dependency.item
        held_back = self.waits_for or item.blockers or self.uncertainties
        return not (item.is_started or item.is_deferred or held_back)

    def render(self) -> str:
        """
        :return: The step as text, its name and state first.
        """
        item = self.dependency.item
        awaited = ", ".join(dependency.reference.text for dependency in self.waits_for)
        lines = [
            f"{self.dependency.reference.text} ({item.status})",
            item.title,
            *(
                f"Pull request: {reference.url} {item.live_state.display_label}"
                for reference in self.dependency.pull_request_references
            ),
            *([f"Waits for: {awaited}"] if awaited else []),
            *(f"Blocked by: {blocker}" for blocker in item.blockers),
            *(f"Unsure: {uncertainty}" for uncertainty in self.uncertainties),
        ]
        return "\n   ".join(lines)


# %% the path


@dataclass(kw_only=True)
class ItemPath:
    """
    The unfinished steps to an item, each after everything it depends on.
    """

    plan_directory: PlanDirectory
    """
    The plans the steps are read from.
    """

    pull_requests: PullRequestSource
    """
    Where the steps' live state is read from.
    """

    steps: dict[DependencyReference, PathStep] = field(default_factory=dict)
    """
    The steps found so far, in order, by the item each is.
    """

    def add_steps_to(self, *, dependency: Dependency) -> None:
        """
        Add every unfinished item the dependency names, each after the steps to what it
        depends on; what only finished work depended on is no step.

        :param dependency: The path's target, or what a step depends on.
        """
        for item in dependency.item_dependencies:
            is_put_off = item.is_deferred and not dependency.is_deferred
            if is_put_off or item.reference in self.steps:
                continue
            live_pull_requests = self.pull_requests.live_pull_requests_of(
                references=item.pull_request_references
            )
            item.classify_live_state(live_pull_requests=live_pull_requests)
            if item.item.is_effectively_done():
                continue
            waits_for = []
            for reference in item.onward_references:
                earlier = self.plan_directory.resolve(reference=reference)
                self.add_steps_to(dependency=earlier)
                if not earlier.is_ready_to_unblock_dependents():
                    waits_for.append(earlier)
            self.steps[item.reference] = PathStep(
                dependency=item, waits_for=tuple(waits_for)
            )

    def render(self) -> str:
        """
        :return: The path as text: what holds for all of it, then each step.
        """
        ready = [item.text for item, step in self.steps.items() if step.can_start_now]
        lines = [
            f"Steps left: {len(self.steps)}, this item included. "
            f"Can start now: {', '.join(ready) or 'none'}"
        ]
        deferred = [
            "this item itself" if item == next(reversed(self.steps)) else item.text
            for item, step in self.steps.items()
            if step.dependency.is_deferred
        ]
        if deferred:
            lines.append(f"Cannot finish while deferred: {', '.join(deferred)}")
        if any(step.uncertainties for step in self.steps.values()):
            lines.append("May lack steps, or hold finished ones: see each Unsure line")
        lines.extend(
            f"{position}. {step.render()}"
            for position, step in enumerate(self.steps.values(), start=1)
        )
        return "\n".join(lines)


# %% the command

plan_path_app = App(name="plan-path", help="Show the steps to a plan item.")
"""
The ``plan-path`` command group.
"""


@plan_path_app.command(name="show")
def show_path(item: str) -> None:
    """
    Print the unfinished steps before a plan item, in order, then the item, with what
    each waits for: until that is done, merged or out of draft.

    :param item: The item, as ``<plan-id>/<item-id>``.
    """
    checkout = ProjectCheckout(project_root=Path.cwd())
    if checkout.notes_branch.fetch_unless_absent() is None:
        raise NotesBranchUnavailableError(detail="no personal-notes branch found")
    with TemporaryDirectory() as plans, TemporaryDirectory() as other_notes:
        path = ItemPath(
            plan_directory=NotesBranchPlansReader.plan_directory(
                plans=checkout.check_out_manifests(destination=Path(plans)).directory,
                project_root=checkout.project_root,
                scratch=Path(other_notes),
            ),
            pull_requests=GitHubPullRequestSource.from_environment(
                reads_check_states=False,
                reads_upstream_pull_requests=False,
                lists_pull_requests=False,
            ),
        )
        target = DependencyReference.from_text(text=item)
        found = path.plan_directory.resolve(reference=target)
        if not found.item_dependencies:
            raise UnknownPathTargetError(target=target)
        path.add_steps_to(dependency=found)
    logger.info(path.render())
