"""
This session's page on the plan site.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from basstler.git.command_options import GitOption
from basstler.github.remote import GitHubRemote
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import PersonalNotesBranch
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan_site.hub import SiteAddress
from basstler.shell_configuration import FetchedBranchReference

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
