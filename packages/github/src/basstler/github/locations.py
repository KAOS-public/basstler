"""
The files and directories the GitHub client and the models of GitHub's data name.
"""

from __future__ import annotations

from pathlib import Path

from basstler.locations import (
    INSTALLED_PACKAGE,
    ActionsWorkflowFile,
    BasstlerRepositoryFile,
    BasstlerRepositoryLocation,
    PackageFile,
    PathEnumeration,
    ProjectFile,
    ShippedPath,
    WorkflowLocation,
)


class GitHubTemplate(PathEnumeration):
    """
    The templates the GitHub client's models render.
    """

    SHARED_TOKEN_STORE_COMMAND = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "shared_token_store_command.sh.jinja"
    )
    """
    The command storing one token, read once at a hidden prompt, as several secrets.
    """

    POST = INSTALLED_PACKAGE.shipped(
        path=ShippedPath.TEMPLATES / "github_post.md.jinja"
    )
    """
    The Markdown of every post basstler writes on GitHub: its marker, then its sections.
    """


class GitHubPackageLocation(PackageFile):
    """
    The files the github distribution ships.
    """

    QUERIES = INSTALLED_PACKAGE.shipped(path=Path("github") / "queries")
    """
    The GraphQL documents the upstream review reader sends.
    """


class GitHubProjectLocation(ProjectFile):
    """
    The files the GitHub client reads in a project.
    """

    ACTIONS_BUDGET = Path(".github") / "actions_budget.py"
    """
    The repository's Actions budget: the limits basstler holds every workflow to.
    """


class SuiteWorkflowLocation(ActionsWorkflowFile):
    """
    The workflows running basstler's own tests.
    """

    TESTS = WorkflowLocation.DIRECTORY / "tests.yml"
    """
    The tests of every pull request and push.
    """

    LINUX_TESTS = WorkflowLocation.DIRECTORY / "linux-tests.yml"
    """
    The shards of one Python, which :attr:`TESTS` calls.
    """


class ReleaseRepositoryLocation(BasstlerRepositoryFile):
    """
    The files of basstler's own repository a release reads.
    """

    PLUGIN_MANIFEST = (
        BasstlerRepositoryLocation.PLUGIN / ".claude-plugin" / "plugin.json"
    )
    """
    The plugin's manifest: its name, description and, once released, version.
    """

    @property
    def path_in_plugin(self) -> Path:
        """
        :return: This file's path from the plugin's root, as the released plugin holds it.
        """
        return self.relative_to(BasstlerRepositoryLocation.PLUGIN)
