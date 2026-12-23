"""
Propose removing the plan site merge workflow an earlier release put on the notes
repository's default branch, and print the step left to the user.

Usage:
    "${BASSTLER_PYTHON}" -m basstler.plan_site.merge_workflow_removal
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from cyclopts import App

from basstler.exit_codes import StackExitCode
from basstler.plan_site.build_start import recorded_site
from basstler.plan_site.publication import clone_publication
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.user_steps import PendingStep
from basstler.standard_streams import StandardStreamHandler
from basstler.upstream_reviews.action.branch import BasstlerSource

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% the proposal


@dataclass(frozen=True, kw_only=True)
class MergeWorkflowRemovalNotice:
    """
    Proposes removing the merge workflow that started :attr:`site`'s build, and tells
    the user why.
    """

    site: SiteRepository
    """
    The repository the plan site is built in.
    """

    def prepare(self) -> Callable[[], str] | None:
        """
        Read whether there is a merge workflow to remove, changing nothing.

        :return: What proposes its removal and answers the step left to the user;
            ``None`` when the default branch holds no merge workflow, or the user closed
            the proposal without merging it.
        """
        propose = clone_publication(
            BasstlerSource.LATEST_RELEASE.value, self.site.hosting_repository.full_name
        ).prepare_merge_workflow_removal()
        return None if propose is None else lambda: self.explain(step=propose())

    @staticmethod
    def explain(*, step: PendingStep) -> str:
        """
        :param step: The step merging the proposal.
        :return: Why the removal is proposed, and the step.
        """
        return (
            "The plan site's merge workflow on the default branch is no longer needed, "
            "and GitHub blocks its trigger on public repositories, so it fails to start "
            f"on every pull request. Its removal is proposed:\n{step.render()}"
        )


# %% the command line

app = App(help=__doc__)
"""
The command, which takes no arguments.
"""


@app.default
def remove_merge_workflow() -> StackExitCode:
    """
    Print the step left to the user once the merge workflow's removal is proposed, and
    nothing when the default branch holds no merge workflow, the user declined its
    removal or no plan site lists this repository.

    :return: :attr:`StackExitCode.SUCCESS`, also when a step is left: the line printed
        is the answer.
    """
    site = recorded_site()
    if site is None:
        return StackExitCode.SUCCESS
    propose = MergeWorkflowRemovalNotice(site=site).prepare()
    if propose is not None:
        logger.info(propose())
    return StackExitCode.SUCCESS


if __name__ == "__main__":
    app()
