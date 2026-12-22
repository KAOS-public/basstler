"""
This session's page on the plan site.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import PersonalNotesBranch
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan_site.hub import SiteAddress
from basstler.shell_configuration import FetchedBranchReference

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
        manifest = self.read_fetched_file(
            path=PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=plan_identifier
            )
        )
        items = PlanManifest.from_yaml(text=manifest or "").items
        return site.page_url(
            repository=repository,
            plan_identifier=plan_identifier,
            item_identifier=next(
                (item.identifier for item in items if item.branch == branch_name), None
            ),
        )
