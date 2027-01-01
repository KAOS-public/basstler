"""
What a session start does for upstream reviews: keep the fork's Action from falling
behind the release the session runs.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.basstler_project import BasstlerProject
from basstler.github.remote import GitHubRemote
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.plugin_root import PluginRoot
from basstler.shell_configuration import PersonalNotesSetting
from basstler.upstream_reviews.action.branch import (
    ActionBranch,
    ActionInstallation,
    InstallationState,
)

# %% the row


class ActionLine(StrEnum):
    """
    What the reviews Action row says.
    """

    RELEASE_NOT_NAMED = (
        "not checked - the plugin names no release for it to run; see the "
        "dependencies line"
    )
    """
    The plugin names no release for the Action to run.
    """

    NOT_INSTALLED = (
        "not installed on the fork - /setup-personal-notes installs it once an "
        "upstream is named"
    )
    """
    The fork has no Action branch, which only setup installs.
    """

    CURRENT = "runs {release}, the release this session runs"
    """
    The Action already runs the session's release.
    """

    NEWER = (
        "runs {installed_release}, newer than {release}, the release this session runs "
        "- left as it is"
    )
    """
    A session on a newer release brought the Action to it.
    """

    UPDATED = (
        "brought from {previous_release} to {release}, the release this session runs"
    )
    """
    The Action ran something else, and now runs the session's release.
    """

    UPDATE_REFUSED = (
        "runs {previous_release}, not {release}, and could not be updated - run: "
        "{interpreter} {install_command}"
    )
    """
    The fork refused the push bringing the Action to the session's release.
    """


# %% the step


@dataclass(frozen=True, kw_only=True)
class UpstreamReviewsActionUpdate(SessionStartStep):
    """
    Brings an Action the fork already has to the release the session runs, unless it runs
    a newer one.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.UPDATE

    @classproperty
    def summary_label(cls) -> str:
        return "reviews Action"

    def run(self, *, project_root: Path) -> StepReport:
        branch_or_tag = BasstlerProject.branch_or_tag_matching(
            plugin=PluginRoot.locate(environment=os.environ)
        )
        if branch_or_tag is None:
            return StepReport(line=ActionLine.RELEASE_NOT_NAMED)
        return self.report_on(
            installation=ActionInstallation(branch_or_tag=branch_or_tag),
            branch=self.fork_branch(project_root=project_root),
        )

    @staticmethod
    def fork_branch(*, project_root: Path) -> RemoteBranch[GitHubRemote]:
        """
        :param project_root: The clone of the fork.
        :return: The fork's Action branch.
        """
        fork = GitHubRemote(
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=project_root
            ),
            location=PersonalNotesSetting.REMOTE.resolve(
                project_root=project_root, environment=os.environ
            ),
        )
        return RemoteBranch(repository=fork, name=ActionBranch.NAME)

    @staticmethod
    def report_on(
        *, installation: ActionInstallation, branch: RemoteBranch[GitHubRemote]
    ) -> StepReport:
        """
        :param installation: The Action as the session's release writes it.
        :param branch: The fork's Action branch.
        :return: What the Action ran, and runs now.
        """
        update = installation.update(branch=branch)
        release = installation.branch_or_tag
        if update.state is InstallationState.MISSING:
            return StepReport(line=ActionLine.NOT_INSTALLED)
        if update.state is InstallationState.CURRENT:
            return StepReport(line=ActionLine.CURRENT.format(release=release))
        if update.state is InstallationState.NEWER:
            return StepReport(
                line=ActionLine.NEWER.format(
                    installed_release=update.installed, release=release
                )
            )
        line = (
            ActionLine.UPDATED if update.push.succeeded else ActionLine.UPDATE_REFUSED
        )
        return StepReport(
            line=line.format(
                previous_release=update.installed or update.state,
                release=release,
                interpreter=sys.executable,
                install_command=ActionBranch.install_module_options(
                    branch_or_tag=release
                ),
            )
        )
