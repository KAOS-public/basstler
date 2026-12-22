"""
What a session start says of the plan site: its address and this session's page on it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePath

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.github.remote import GitHubRemote
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import PersonalNotesBranch, PersonalNotesLocation
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan_site.hub import PlanHub, SiteAddress
from basstler.plan_site.locations import SiteProjectLocation
from basstler.playbook.session_start import (
    SessionStartPhase,
    SessionStartStep,
    StepReport,
)
from basstler.shell_configuration import FetchedBranchReference

# %% the row


class SessionPageLine(StrEnum):
    """
    What the plan site row says.
    """

    NOT_REGISTERED = (
        "none on '{branch_name}' - /setup-personal-notes registers this repository on "
        "your plan site"
    )
    """
    The notes branch has no hub file.
    """

    REGISTERED = "{site} - this session: {position}"
    """
    The plan site, and where this session's work sits on it.
    """

    NOT_PUBLISHED = "not published yet"
    """
    What stands for the address of a site none was chosen for.
    """


# %% this session's place on the site


@dataclass(frozen=True, kw_only=True)
class SessionPlace:
    """
    The branch a session works on, looked up in the notes its session start fetched.
    """

    notes_branch: PersonalNotesBranch
    """
    The notes, reached from the checkout the session works in.
    """

    def fetched_file(self, *, path: str | PurePath) -> str | None:
        """
        :param path: A file's path on the notes branch.
        :return: Its text, ``None`` when the fetched notes have no such file.
        """
        return self.notes_branch.git.file_at(
            commit=FetchedBranchReference.PERSONAL_NOTES.value, path=path
        )

    def page_url(self, *, site: SiteAddress) -> str:
        """
        :param site: The site the notes name.
        :return: The address of the card of the branch's item, else of its plan's page,
            else of the notes repository's plans; the site's own where the notes' remote
            names no repository.
        """
        git = self.notes_branch.git
        remote = GitHubRemote(git=git, location=self.notes_branch.serving_remote())
        if remote.github_repository is None:
            return site.site_url
        branch_name = git.run("branch", GitOption.SHOW_CURRENT)
        index = self.fetched_file(path=ProjectLocation.PLAN_BRANCH_INDEX) or ""
        plan_identifier = BranchIndex.plan_identifiers_by_branch(text=index).get(
            branch_name
        )
        if plan_identifier is None:
            return site.page_url(repository=remote.github_repository)
        manifest = self.fetched_file(
            path=PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=plan_identifier
            )
        )
        items = PlanManifest.from_yaml(text=manifest or "").items
        return site.page_url(
            repository=remote.github_repository,
            plan_identifier=plan_identifier,
            item_identifier=next(
                (item.identifier for item in items if item.branch == branch_name), None
            ),
        )


@dataclass(frozen=True, kw_only=True)
class SessionPageReport(SessionStartStep):
    """
    Names the plan site and this session's page on it.
    """

    @classproperty
    def phase(cls) -> SessionStartPhase:
        return SessionStartPhase.CHECK

    @classproperty
    def summary_label(cls) -> str:
        return "plan site"

    def run(self, *, project_root: Path) -> StepReport:
        location = PersonalNotesLocation.resolve(
            project_root=project_root, environment=os.environ
        )
        git = GitCommandRunner.build_with_network_timeout(
            working_directory=project_root
        )
        place = SessionPlace(
            notes_branch=PersonalNotesBranch(location=location, git=git)
        )
        hub = PlanHub.from_yaml(
            text=place.fetched_file(path=SiteProjectLocation.PLAN_HUB)
        )
        if hub is None:
            return StepReport(
                line=SessionPageLine.NOT_REGISTERED.format(branch_name=location.branch)
            )
        site = hub.site_url or SessionPageLine.NOT_PUBLISHED
        position = (
            place.page_url(site=SiteAddress(site_url=hub.site_url))
            if hub.site_url
            else ""
        )
        return StepReport(
            line=SessionPageLine.REGISTERED.format(site=site, position=position)
        )
