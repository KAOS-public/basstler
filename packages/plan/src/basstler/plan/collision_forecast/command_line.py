"""
The ``basstler plan`` commands: choosing which items to start side by side.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
from basstler.plan.check_scope_overlap import changed_paths_since_base
from basstler.plan.collision_forecast.change_forecast import (
    ChangeForecast,
    ChangeForecaster,
)
from basstler.plan.collision_forecast.exceptions import PlanStartExitCode
from basstler.plan.collision_forecast.planned_items import PlannedItem, PlannedItems
from basstler.plan.collision_forecast.start_set import StartSet, StartSetChooser
from basstler.shell_configuration import FetchedBranchReference
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% the forecast of a checkout


@dataclass(frozen=True, kw_only=True)
class CheckoutForecast:
    """
    Forecasts the items of one checkout's plans, from what was last fetched.
    """

    git: GitCommandRunner
    """
    The checkout.
    """

    remote: str
    """
    The remote holding the repository's branches.
    """

    base: str
    """
    The branch the work starts from.
    """

    notes: str
    """
    The reference holding the plans.
    """

    @property
    def base_reference(self) -> str:
        """
        Where the checkout keeps the branch the work starts from.
        """
        return f"{self.remote}/{self.base}"

    @cached_property
    def items(self) -> PlannedItems:
        """
        The items of the repository's plans.
        """
        return PlannedItems.at(
            notes_commit=self.git.commit_at(reference=self.notes),
            repository=Repository.from_configured_remote(
                git=self.git, remote=self.remote
            ),
            git=self.git,
        )

    @cached_property
    def forecaster(self) -> ChangeForecaster:
        """
        What forecasts the items.
        """
        return ChangeForecaster.at(
            main_commit=self.git.commit_at(reference=self.base_reference),
            notes_commit=self.git.commit_at(reference=self.notes),
            git=self.git,
        )

    def forecast(self, *, planned: PlannedItem) -> ChangeForecast:
        """
        :param planned: An item.
        :return: What it will probably change, the files its branch has changed already
            being certain.
        """
        forecast = self.forecaster.forecast(work=planned.description)
        branch = f"{self.remote}/{planned.item.branch}"
        if planned.item.branch is None or not self.git.commit_or_none(reference=branch):
            return forecast
        changed = changed_paths_since_base(
            self.git.working_directory, self.base_reference, branch
        )
        return forecast.with_changed(paths=map(PurePosixPath, changed))

    def start_set(
        self, *, running: tuple[str, ...], plans: tuple[str, ...], count: int
    ) -> StartSet:
        """
        :param running: The work already running, as :meth:`PlannedItems.named` takes it.
        :param plans: The plans to start items of, every plan when none is given.
        :param count: How many items to start at most.
        :return: Which items to start.
        """
        return StartSetChooser().choose(
            candidates=[
                self.forecast(planned=planned)
                for planned in self.items.startable()
                if not plans or planned.manifest.identifier in plans
            ],
            running=[
                self.forecast(planned=self.items.named(text=text)) for text in running
            ],
            count=count,
        )


def report_lines(*, start_set: StartSet) -> Iterator[str]:
    """
    :param start_set: What to start.
    :return: It and why each other item waits, line by line.
    """
    yield f"Start side by side ({len(start_set.chosen)}):"
    for forecast in start_set.chosen:
        yield f"  {forecast.work.label}"
    yield f"Wait, because they probably collide ({len(start_set.left_out)}):"
    for collision in start_set.left_out:
        files = ", ".join(path.as_posix() for path in collision.shared_paths)
        yield (
            f"  {collision.candidate.work.label}: risk {collision.risk:.2f} with "
            f"{collision.obstacle.work.label}, both likely in {files}"
        )
    yield f"Could start too, but enough was chosen ({len(start_set.not_needed)})."


# %% the command


class PlanCommand(BasstlerCommand):
    """
    The ``basstler plan`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """:return: The word invoking the command group."""
        return "plan"

    START_SET = "start-set"
    """
    Choose items that can be worked on side by side.
    """


plan_app = App(name=PlanCommand.group, help="Choose which plan items to start.")
"""
The ``plan`` command group.
"""


@plan_app.command(name=PlanCommand.START_SET)
def print_start_set(
    *,
    running: tuple[str, ...] = (),
    plan: tuple[str, ...] = (),
    count: int = 5,
    remote: str = "origin",
    base: str = "main",
    notes: str = FetchedBranchReference.PERSONAL_NOTES,
) -> PlanStartExitCode:
    """
    Print the most startable items that probably do not change the same files as each
    other or as the running work, and why each other one waits.

    :param running: Running work, as ``<plan-id>/<item-id>`` or its pull request's
        number; repeat for each.
    :param plan: A plan to start items of, every plan when none is given; repeat for
        each.
    :param count: How many items to start at most.
    :param remote: The remote holding the repository's branches.
    :param base: The branch the work starts from.
    :param notes: The reference holding the plans, as last fetched.
    :raises UnknownWorkError: If no plan holds the running work.
    """
    checkout = CheckoutForecast(
        git=GitCommandRunner(working_directory=Path.cwd()),
        remote=remote,
        base=base,
        notes=notes,
    )
    start_set = checkout.start_set(running=running, plans=plan, count=count)
    for line in report_lines(start_set=start_set):
        logger.info(line)
    return PlanStartExitCode.SUCCESS
