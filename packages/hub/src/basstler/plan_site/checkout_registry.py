"""
The registry the notes of a checkout name.
"""

from __future__ import annotations

import os
from pathlib import Path

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.remote import GitHubRemote
from basstler.github.repository import Repository
from basstler.plan_site.exceptions import NoRegistryNamed
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.shell_configuration import PersonalNotesSetting


class CheckoutRegistry:
    """
    Reads which registry a checkout's notes name.
    """

    @staticmethod
    def notes_branch_of_checkout(*, project_root: Path) -> RemoteBranch | None:
        """
        :param project_root: The directory the command runs in.
        :return: The checkout's notes branch, ``None`` when it is no checkout or has no
            remote of the name its notes are set to.
        """
        git = GitCommandRunner(working_directory=project_root)
        if not git.attempt("rev-parse", GitOption.GIT_DIRECTORY).succeeded:
            return None
        notes_remote = PersonalNotesSetting.REMOTE.resolve(
            project_root=project_root, environment=os.environ
        )
        if git.is_unknown_remote_name(remote=notes_remote):
            return None
        return RemoteBranch(
            repository=GitHubRemote(
                git=GitHubLoginLendingRunner(
                    working_directory=project_root, is_attended=False
                ),
                location=notes_remote,
            ),
            name=PersonalNotesSetting.BRANCH.resolve(
                project_root=project_root, environment=os.environ
            ),
        )

    @classmethod
    def registry_of_checkout(cls, *, project_root: Path) -> Repository | None:
        """
        :param project_root: The directory the command runs in.
        :return: The registry the checkout's notes name, ``None`` when it has no notes
            or they hold no hub file.
        :raises GitCommandFailed: If the notes cannot be read.
        """
        notes_branch = cls.notes_branch_of_checkout(project_root=project_root)
        if notes_branch is None:
            return None
        hub = PlanHub.from_yaml(
            text=notes_branch.read_file(path=SiteProjectLocation.PLAN_HUB)
        )
        if hub is None or hub.registry is None:
            return None
        return Repository.parse(text=hub.registry)

    @classmethod
    def registry_of_working_directory(cls) -> Repository:
        """
        :raises NoRegistryNamed: If the checkout's notes name none.
        :return: The registry the notes of the working directory's checkout name.
        """
        registry = cls.registry_of_checkout(project_root=Path.cwd())
        if registry is None:
            raise NoRegistryNamed(working_directory=Path.cwd())
        return registry
