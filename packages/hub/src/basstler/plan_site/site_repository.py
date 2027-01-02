"""
The repository the user owns that builds and serves the plan site.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit

from basstler.git.commands import GitCommandResult
from basstler.git.remote_branch import RemoteBranch
from basstler.github import token_form
from basstler.github.permission_level import PermissionLevel
from basstler.github.repository import HasRepository, Repository
from basstler.plan_site.environment import SiteBasstlerVariable
from basstler.plan_site.locations import SiteWorkflowLocation, SiteProjectLocation
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.workflows import (
    GitHubCommandLineOption,
    PlanSiteJob,
    PlanSiteSecret,
    WorkflowFile,
)

PAGES_HOST_SUFFIX = ".github.io"
"""
What the host of every address GitHub Pages serves a user's site from ends with.
"""

# %% its commands


class PlanSiteCommand(StrEnum):
    """
    The command lines a message tells its reader to run for the plan site.
    """

    BUILD_START = (
        f'"${{{SiteBasstlerVariable.PYTHON}}}" -m basstler.plan_site.build_start'
    )
    """
    Starts the site's build again, once this session can.
    """


# %% the site repository


@dataclass(frozen=True, kw_only=True)
class SiteRepository(HasRepository):
    """
    The repository the user owns that builds and serves the plan site.
    """

    @classmethod
    def default_for(
        cls, *, notes_repository: Repository, name: str = "plans"
    ) -> SiteRepository:
        """
        :param notes_repository: The repository whose plans the site publishes.
        :param name: The site repository's name.
        :return: The repository of that name under the same owner.
        """
        return cls(repository=Repository(owner=notes_repository.owner, name=name))

    @classmethod
    def from_site_url(cls, *, site_url: str) -> SiteRepository | None:
        """
        The inverse of :attr:`site_url`, with the owner in the lower case its host has.

        :param site_url: The address the site is served from.
        :return: The repository serving it, ``None`` when it is not on GitHub Pages.
        """
        address = urlsplit(site_url)
        if not address.hostname or not address.hostname.endswith(PAGES_HOST_SUFFIX):
            return None
        owner = address.hostname.removesuffix(PAGES_HOST_SUFFIX)
        name = address.path.strip("/") or address.hostname
        return cls(repository=Repository(owner=owner, name=name))

    @classmethod
    def from_dispatch_workflow(cls, *, workflow_text: str) -> SiteRepository:
        """
        :param workflow_text: A dispatch workflow as written on a notes branch.
        :return: The site repository it starts the build in.
        """
        (step,) = (
            WorkflowFile.from_yaml(workflow_text=workflow_text)
            .jobs[PlanSiteJob.DISPATCH]
            .steps
        )
        words = shlex.split(step.command)
        site = words[words.index(GitHubCommandLineOption.REPOSITORY) + 1]
        return cls(repository=Repository.parse(text=site))

    @classmethod
    def recorded_on(cls, *, notes_branch: RemoteBranch) -> SiteRepository | None:
        """
        :param notes_branch: The notes branch.
        :return: The site repository its dispatch workflow starts the build in, else the
            one serving the site its hub file names, ``None`` when it records neither.
        :raises GitCommandFailed: If the notes branch cannot be read.
        """
        read = cls.attempt_recorded_on(notes_branch=notes_branch)
        if read.failure is not None:
            read.failure.raise_if_failed()
        return read.site

    @classmethod
    def attempt_recorded_on(cls, *, notes_branch: RemoteBranch) -> RecordedSiteRead:
        """
        :meth:`recorded_on`, with a remote that cannot be read answered instead of
        raised.

        A clone without a remote of the name its notes are set to records none.
        """
        remote = notes_branch.repository
        if remote.git.is_unknown_remote_name(remote=remote.location):
            return RecordedSiteRead()
        tip = notes_branch.attempt_read_tip()
        if tip.commit is None:
            return RecordedSiteRead(failure=tip.failure)
        return RecordedSiteRead(
            site=cls.recorded_in(
                read_file=lambda path: remote.git.read_file_at(
                    revision=tip.commit, path=path
                )
            )
        )

    @classmethod
    def recorded_in(
        cls, *, read_file: Callable[[Path], str | None]
    ) -> SiteRepository | None:
        """
        :meth:`recorded_on`, for notes read another way.

        :param read_file: Answers the text of a file of the notes branch, ``None`` for a
            file it does not hold.
        """
        dispatch_text = read_file(SiteWorkflowLocation.PLAN_SITE_DISPATCH)
        if dispatch_text is not None:
            return cls.from_dispatch_workflow(workflow_text=dispatch_text)
        hub = PlanHub.from_yaml(text=read_file(SiteProjectLocation.PLAN_HUB))
        if hub is None or hub.site_url is None:
            return None
        return cls.from_site_url(site_url=hub.site_url)

    def token_form_url(self, *, token_name: str = "basstler plan site") -> str:
        """
        :param token_name: The name the form fills in.
        :return: The fine-grained token form with everything filled in that starting
            the build needs, except the repository, which the form cannot be given.
        """
        return token_form.FineGrainedTokenForm(
            name=token_name,
            description=f"Starts the plan site build in {self.repository.full_name}",
            resource_owner=self.repository.owner,
            permissions={
                token_form.RepositoryPermission.ACTIONS: PermissionLevel.WRITE
            },
        ).url

    def token_use(self, *, stored_on: Sequence[Repository]) -> token_form.TokenUse:
        """
        :param stored_on: The repositories whose Actions start the build.
        :return: What the token starting the build reaches, and where it is stored.
        """
        return token_form.TokenUse(
            purpose=f"starts the plan site build in {self.repository.full_name}",
            repositories=(self.repository,),
            permissions={
                token_form.RepositoryPermission.ACTIONS: PermissionLevel.WRITE
            },
            secret=PlanSiteSecret.TOKEN,
            stored_on=tuple(stored_on),
        )

    @property
    def site_url(self) -> str:
        """
        :return: The address GitHub Pages serves the repository's site from.
        """
        host = f"{self.repository.owner.lower()}{PAGES_HOST_SUFFIX}"
        if self.repository.name.lower() == host:
            return f"https://{host}/"
        return f"https://{host}/{self.repository.name}/"


# %% reading the recorded one


@dataclass(frozen=True, kw_only=True)
class RecordedSiteRead:
    """
    What reading the site repository a notes branch records came to.
    """

    site: SiteRepository | None = None
    """
    The site repository, ``None`` when the notes record none or the read failed.
    """

    failure: GitCommandResult | None = None
    """
    The failed command that leaves unknown what the notes record, ``None`` when they
    were read.
    """
