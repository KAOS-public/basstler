"""
The ``basstler plan-path`` command: the steps to one plan item.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from cyclopts import App

from basstler.exit_codes import ExitCode
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.plan.dependencies import DependencyReference
from basstler.plan.item_bootstrap.documents import ProjectCheckout
from basstler.plan.item_path import ItemPath
from basstler.plan.other_repository_plans import NotesBranchPlansReader
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""


class PlanPathExitCode(ExitCode):
    """
    What a ``basstler plan-path`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The path was printed, and is complete.
    """

    INCOMPLETE = 2
    """
    The path was printed, and says where steps may be missing from it.
    """


plan_path_app = App(name="plan-path", help="Show the steps to a plan item.")
"""
The ``plan-path`` command group.
"""


@plan_path_app.command(name="show")
def show_path(item: str) -> PlanPathExitCode:
    """
    Print every unfinished step before a plan item, in order, then the item, and what
    each waits for.

    :param item: The item, as ``<plan-id>/<item-id>``.
    """
    checkout = ProjectCheckout(project_root=Path.cwd())
    checkout.fetch_notes_branch()
    with (
        tempfile.TemporaryDirectory() as plans,
        tempfile.TemporaryDirectory() as other_notes,
    ):
        path = ItemPath.compute(
            target=DependencyReference.from_text(text=item),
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
    logger.info(path.render())
    return PlanPathExitCode.SUCCESS if path.is_complete else PlanPathExitCode.INCOMPLETE
