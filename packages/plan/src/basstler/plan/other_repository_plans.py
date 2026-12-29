"""
The plans of another repository's notes, read live off its notes branch.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from basstler.git.branch import Branch
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.repository import GitHubAddress, Repository
from basstler.plan.dependencies import PlanDirectory, RepositoryPlansReader
from basstler.plan.item_bootstrap.documents import ProjectCheckout
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.plan.locations import OtherRepositoryNotesLocation
from basstler.shell_configuration import FetchedBranchReference, PersonalNotesSetting
from basstler.standard_streams import StandardStreamHandler
from basstler.git_vocabulary.option import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which says why a repository's plans could not be read.
"""

# %% the reader


@dataclass(frozen=True, kw_only=True)
class NotesBranchPlansReader(RepositoryPlansReader):
    """
    Fetches another repository's notes branch, with ``gh``'s login lent to git, and
    writes its plans' manifests out where a :class:`PlanDirectory` reads them; notes
    already written to :attr:`scratch` are read again without a fetch.
    """

    scratch: Path
    """
    A directory of its own to fetch into, one subdirectory a repository.
    """

    notes_branch_name: str
    """
    The name of the branch every repository keeps its notes on.
    """

    remote_root: str = GitHubAddress.WEB
    """
    Where repositories are fetched from, as :meth:`Repository.clone_url_under` takes it.
    """

    @classmethod
    def plan_directory(
        cls, *, plans: Path, project_root: Path, scratch: Path
    ) -> PlanDirectory:
        """
        :param plans: The plans of *project_root*'s notes, one directory a plan.
        :param project_root: A clone whose notes settings name its notes.
        :param scratch: A directory of its own to fetch other repositories' notes into.
        :return: Those plans, reading another repository's off the notes branch the
            clone's own notes are kept on, the first time a reference names it.
        """
        access = NotesRepositoryAccess.from_clone(
            project_root=project_root, environment=os.environ
        )
        return PlanDirectory(
            directory=plans,
            repository=access.notes_repository if access is not None else None,
            other_repositories=cls(
                scratch=scratch,
                notes_branch_name=PersonalNotesSetting.BRANCH.resolve(
                    project_root=project_root, environment=os.environ
                ),
            ),
        )

    def read(self, *, repository: Repository) -> PlanDirectory | None:
        notes = self.scratch / repository.owner / repository.name
        plans = notes / OtherRepositoryNotesLocation.PLANS
        if plans.is_dir():
            return PlanDirectory(directory=plans, repository=repository)
        notes_branch = Branch(repository=repository, name=self.notes_branch_name)
        checkout = notes / OtherRepositoryNotesLocation.CLONE
        checkout.mkdir(parents=True, exist_ok=True)
        git = GitHubLoginLendingRunner(working_directory=checkout)
        git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
        fetched = git.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_TAGS,
            GitOption.LATEST_COMMIT_ONLY,
            GitOption.END_OF_OPTIONS,
            repository.clone_url_under(root=self.remote_root),
            f"+{notes_branch.reference}:{FetchedBranchReference.PERSONAL_NOTES}",
        )
        if not fetched.succeeded:
            logger.warning(
                f"{repository.full_name}: cannot read {notes_branch.name}: "
                f"{fetched.error_output}; its plans are unverified"
            )
            return None
        plans.mkdir()
        ProjectCheckout(project_root=checkout).check_out_manifests(destination=plans)
        return PlanDirectory(directory=plans, repository=repository)
