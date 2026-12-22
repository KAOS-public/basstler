"""
What a session start says of the plan site: its address and this session's page on it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePath, PurePosixPath

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.github.repository import Repository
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


UNPUBLISHED_SITE_ADDRESS = "not published yet"
"""
What stands for the address of a site none was chosen for.
"""


# %% the notes that place this session on the site


@dataclass(frozen=True, kw_only=True)
class SessionNotes:
    """
    The notes a session's start fetched, which say where the site shows its work.
    """

    notes_branch: PersonalNotesBranch
    """
    The branch holding them, reached from the checkout the session works in.
    """

    def read_fetched_file(self, *, path: str | PurePath) -> str | None:
        """
        :param path: A file's path on the notes branch.
        :return: Its text, ``None`` when the fetched notes have no such file.
        :raises GitCommandFailed: If git cannot read the notes or the file they hold.
        """
        return self.notes_branch.git.read_file_at(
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
        remote = self.notes_branch.serving_remote()
        remote_url = git.configured_remote_url(remote=remote) or remote
        if not Repository.names_a_repository(url=remote_url):
            return site.site_url
        repository = Repository.from_remote_url(url=remote_url)
        branch_name = git.checked_out_branch()
        index = self.read_fetched_file(path=ProjectLocation.PLAN_BRANCH_INDEX) or ""
        plan_identifier = BranchIndex.plan_identifiers_by_branch(text=index).get(
            branch_name
        )
        if plan_identifier is None:
            return site.page_url(repository=repository)
        manifest_path = PurePosixPath(
            PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=plan_identifier
            )
        )
        items = PlanManifest.from_yaml(
            text=self.read_fetched_file(path=manifest_path) or "", path=manifest_path
        ).items
        return site.page_url(
            repository=repository,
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
        notes = SessionNotes(
            notes_branch=PersonalNotesBranch(
                location=location, git=GitCommandRunner(working_directory=project_root)
            )
        )
        hub = PlanHub.from_yaml(
            text=notes.read_fetched_file(path=SiteProjectLocation.PLAN_HUB)
        )
        if hub is None:
            return StepReport(
                line=SessionPageLine.NOT_REGISTERED.format(branch_name=location.branch)
            )
        site = hub.site_url or UNPUBLISHED_SITE_ADDRESS
        position = (
            notes.page_url(site=SiteAddress(site_url=hub.site_url))
            if hub.site_url
            else ""
        )
        return StepReport(
            line=SessionPageLine.REGISTERED.format(site=site, position=position)
        )
