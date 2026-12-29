"""
A plan's two documents on the personal-notes branch, and the checkout they are read
through.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from basstler.bash import Bash
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.locations import PlanPluginLocation
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.item_bootstrap.exceptions import (
    NotesBranchUnavailableError,
    PlanAddressUnavailableError,
    PlanNotWrittenError,
    PlanSaveRefusedError,
    UnknownItemError,
    UnknownPlanError,
)
from basstler.plan.item_bootstrap.vocabulary import PlanSavingOption
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.merge import PlanMerge, PlanVersion
from basstler.plan.model import (
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.plugin_root import PluginRoot
from basstler.shell_configuration import (
    FetchedBranchReference,
    ShellConfigurationFunction,
)
from basstler.text_file import TextFile
from basstler.git.remote import Remote
from basstler.git.remote_branch import RemoteBranch

# %% the plan on the personal-notes branch


@dataclass(frozen=True, kw_only=True)
class ProjectCheckout:
    """
    The repository a plan item is bootstrapped in, and the git commands run within it.
    """

    project_root: Path
    """
    The repository to run within.
    """

    @property
    def notes_branch(self) -> PersonalNotesBranch:
        """
        The personal-notes branch the checkout's settings name.
        """
        return PersonalNotesBranch.from_clone(
            git=GitCommandRunner(working_directory=self.project_root),
            environment=os.environ,
        )

    def attempt_git(self, *arguments: str) -> GitCommandResult:
        """
        Run a git command in the checkout whose failure is an expected outcome.

        :param arguments: The arguments to pass to git.
        :return: The finished command, its output stripped of its trailing newlines
            alone, so a document it shows keeps its first lines.
        """
        finished = GitCommandRunner(working_directory=self.project_root).attempt(
            *arguments, strip_output=False
        )
        return replace(finished, output=finished.output.rstrip("\n"))

    def run_git(self, *arguments: str) -> str:
        """
        Run git in the checkout and return its standard output.

        :param arguments: The arguments to pass to git.
        :raises GitCommandFailed: If git reports an error.
        :return: Standard output, stripped of its trailing newlines.
        """
        return self.attempt_git(*arguments).raise_if_failed().output

    def fetch_notes_branch(self) -> None:
        """
        Fetch the personal-notes branch into
        :attr:`FetchedBranchReference.PERSONAL_NOTES`.

        :raises NotesBranchUnavailableError: If the notes branch cannot be fetched.
        """
        if self.notes_branch.fetch_if_present() is None:
            raise NotesBranchUnavailableError(detail="no personal-notes branch found")

    def branch_is_published(self, *, branch: str, remote: str) -> bool:
        """
        :param branch: The branch to look for.
        :param remote: The remote to ask.
        :return: Whether *remote* already carries *branch*.
        :raises GitCommandFailed: If *remote* cannot be read.
        """
        remote_branch = RemoteBranch(
            repository=Remote(
                git=GitCommandRunner(working_directory=self.project_root),
                location=remote,
            ),
            name=branch,
        )
        return bool(remote_branch.listing_attempt().raise_if_failed().output)

    def notes_branch_paths(self, *, directory: Path) -> list[PurePosixPath]:
        """
        :param directory: A directory of the notes branch, relative to its root.
        :return: Every file under *directory* on the fetched notes branch, relative to
            its root; none when the branch has no such directory.
        """
        return list(
            GitCommandRunner(working_directory=self.project_root).paths_at(
                directory,
                revision=UnresolvedRevision(
                    expression=FetchedBranchReference.PERSONAL_NOTES
                ),
            )
        )

    def check_out_manifests(self, *, destination: Path) -> PlanDirectory:
        """
        Write every plan's manifest on the fetched notes branch out as plain files.

        :param destination: An empty directory to write into, one subdirectory per plan.
        :return: The plans the manifests were written to.
        """
        for path in self.notes_branch_paths(directory=ProjectLocation.PLANS):
            if (
                path.name != PlanDocument.MANIFEST
                or path.parent.parent != PurePosixPath(ProjectLocation.PLANS)
            ):
                continue
            manifest = destination / path.parent.name / PlanDocument.MANIFEST
            manifest.parent.mkdir(parents=True)
            TextFile(path=manifest).write(
                text=self.run_git(
                    GitSubcommand.SHOW,
                    FetchedBranchReference.PERSONAL_NOTES.file_at(path=path),
                )
                + "\n"
            )
        return PlanDirectory(directory=destination)

    def plan_address(self, *, plan_identifier: str) -> str:
        """
        Where a plan is read, per the fetched notes branch: its page on the plan site
        when the hub file gives one, else its manifest on the notes branch.

        :param plan_identifier: The plan's id.
        :raises PlanAddressUnavailableError: If there is no page and the notes remote
            names no GitHub repository.
        :return: The address.
        """
        page = ShellConfigurationFunction.PLAN_SITE_PAGE_URL.run(
            plan_identifier, project_root=self.project_root
        ).stdout.strip()
        if page:
            return page
        access = NotesRepositoryAccess.from_clone(
            project_root=self.project_root, environment=os.environ
        )
        if access is None:
            raise PlanAddressUnavailableError(plan_identifier=plan_identifier)
        notes_repository = access.notes_repository
        return notes_repository.file_url(
            branch=Branch(
                repository=notes_repository,
                name=PersonalNotesLocation.resolve(
                    project_root=self.project_root, environment=os.environ
                ).branch,
            ),
            file_path=PlanDocument.MANIFEST.path_within_notes_branch(
                plan_identifier=plan_identifier
            ),
        )

    def plan_tracking(self, *, branch: str) -> str | None:
        """
        The plan that tracks *branch*, per the branch index on the freshly fetched notes
        branch.

        :param branch: The branch to look up.
        :raises MalformedBranchIndexError: If a line of the index is not a branch and a
            plan.
        :raises NotesBranchUnavailableError: If the notes branch cannot be fetched.
        :return: The plan's id, or ``None`` when no plan claims the branch.
        """
        self.fetch_notes_branch()
        index = self.notes_branch.text_of(path=ProjectLocation.PLAN_BRANCH_INDEX)
        return BranchIndex.plan_identifiers_by_branch(text=index or "").get(branch)


@dataclass(frozen=True, kw_only=True)
class PlanDocuments:
    """
    One plan's manifest and roadmap as they stand on the personal-notes branch.
    """

    plan_identifier: str
    """
    The plan's id.
    """

    manifest_text: str
    """
    The manifest's raw text, patched by line rather than re-serialized.
    """

    roadmap_text: str
    """
    The roadmap's raw markdown.
    """

    read_at: GitCommit
    """
    The personal-notes commit both documents were read at.
    """

    @classmethod
    def load(cls, *, plan_identifier: str, project_root: Path) -> PlanDocuments:
        """
        Read a plan's manifest and roadmap off the freshly fetched notes branch.

        The fetch happens here, immediately before the caller's edit, so an edit is
        never applied to a copy loaded earlier in the session.

        :param plan_identifier: The plan's id.
        :param project_root: The repository to read within.
        :raises UnknownPlanError: If the plan has no manifest on the branch.
        :return: The loaded documents.
        """
        checkout = ProjectCheckout(project_root=project_root)
        checkout.fetch_notes_branch()
        return cls.read_fetched(plan_identifier=plan_identifier, checkout=checkout)

    @classmethod
    def read_fetched(
        cls, *, plan_identifier: str, checkout: ProjectCheckout
    ) -> PlanDocuments:
        """
        Read a plan's manifest and roadmap off the notes branch as last fetched.

        :param plan_identifier: The plan's id.
        :param checkout: The repository the notes branch was fetched into.
        :raises UnknownPlanError: If the plan has no manifest on the branch.
        :return: The documents read.
        """
        contents = {}
        for document in PlanDocument:
            path = document.path_within_notes_branch(plan_identifier=plan_identifier)
            shown = checkout.attempt_git(
                GitSubcommand.SHOW,
                FetchedBranchReference.PERSONAL_NOTES.file_at(path=path),
            )
            if not shown.succeeded:
                raise UnknownPlanError(
                    plan_identifier=plan_identifier, manifest_path=path
                )
            contents[document] = f"{shown.output}\n"
        return cls(
            plan_identifier=plan_identifier,
            manifest_text=contents[PlanDocument.MANIFEST],
            roadmap_text=contents[PlanDocument.ROADMAP],
            read_at=GitCommit(
                object_hash=checkout.run_git(
                    GitSubcommand.REVISION_PARSE, FetchedBranchReference.PERSONAL_NOTES
                )
            ),
        )

    @property
    def version(self) -> PlanVersion:
        """
        Both documents, as the plan version they were read as.
        """
        return PlanVersion(
            manifest_text=self.manifest_text, roadmap_text=self.roadmap_text
        )

    @property
    def manifest(self) -> dict[str, Any]:
        """
        The parsed manifest, for reading fields rather than editing them.
        """
        return yaml.safe_load(self.manifest_text)

    def repository_for(self, *, item_identifier: str) -> Repository:
        """
        The repository an item's pull request belongs to.

        :param item_identifier: The item's id.
        :raises UnknownItemError: If no item carries that id.
        :return: The item's own repository, or the plan's default one.
        """
        item = PlanItem(content=self.item(item_identifier=item_identifier))
        return PlanManifest(content=self.manifest).repository_of(item=item)

    def item(self, *, item_identifier: str) -> dict[str, Any]:
        """
        One item's parsed mapping.

        :param item_identifier: The item's id, or its branch when it has no id.
        :raises UnknownItemError: If no item matches.
        :return: The item's mapping.
        """
        for candidate in self.manifest.get(ManifestKey.ITEMS.key) or []:
            identifier = candidate.get(ManifestKey.IDENTIFIER.key) or candidate.get(
                ManifestKey.BRANCH.key
            )
            if identifier == item_identifier:
                return candidate
        raise UnknownItemError(
            plan_identifier=self.plan_identifier, item_identifier=item_identifier
        )

    def has_item(self, *, item_identifier: str) -> bool:
        """
        Whether the plan already tracks an item under *item_identifier*.

        :param item_identifier: The item's id.
        :return: True when an entry exists.
        """
        try:
            self.item(item_identifier=item_identifier)
        except UnknownItemError:
            return False
        return True

    def save(
        self, *, manifest_text: str, roadmap_text: str, project_root: Path
    ) -> PlanVersion:
        """
        Push an edited manifest and roadmap through ``save-plan.sh`` as edits of the
        documents read at :attr:`read_at`, then read the notes branch back to confirm
        they landed.

        :param manifest_text: The full manifest to write.
        :param roadmap_text: The full roadmap to write.
        :param project_root: The repository to run the script from.
        :raises PlanSaveRefusedError: If the script refuses the documents.
        :raises PlanNotWrittenError: If the branch does not carry the edit afterwards.
        :return: The plan as the branch then carries it, without what has landed.
        """
        written = {
            PlanDocument.MANIFEST: manifest_text,
            PlanDocument.ROADMAP: roadmap_text,
        }
        PlanSaveScript(plan_identifier=self.plan_identifier, read_at=self.read_at).run(
            version=PlanVersion(manifest_text=manifest_text, roadmap_text=roadmap_text),
            project_root=project_root,
        )
        return self.confirm_written(written=written, project_root=project_root)

    def stored_version(self, *, project_root: Path) -> PlanVersion:
        """
        :param project_root: The repository to read within.
        :return: The plan on the freshly fetched notes branch, absent once a save removed
            it with its last item.
        """
        checkout = ProjectCheckout(project_root=project_root)
        checkout.fetch_notes_branch()
        if not checkout.notes_branch_paths(
            directory=ProjectLocation.PLANS / self.plan_identifier
        ):
            return PlanVersion.absent()
        return self.read_fetched(
            plan_identifier=self.plan_identifier, checkout=checkout
        ).version

    def confirm_written(
        self, *, written: dict[PlanDocument, str], project_root: Path
    ) -> PlanVersion:
        """
        Check that the notes branch carries every change the save made to the documents
        as they were read, as the save stores them: without the items that landed,
        whether the session or the save itself found that they had.

        :param written: The content each document was saved with.
        :param project_root: The repository to read within.
        :raises PlanNotWrittenError: If the branch lacks a change the save made, also
            when it lacks the plan, removed with its last item.
        :return: The plan as the branch carries it, absent once a save removed it with
            its last item.
        """
        stored = self.stored_version(project_root=project_root)
        saved = PlanManifest(content=yaml.safe_load(written[PlanDocument.MANIFEST]))
        # An edited item missing from the branch is not taken for landed: its edit is lost.
        landed_unedited = {
            item.identifier
            for item in saved.items
            if item.identifier not in stored.items_by_identifier
            and item.content == self.version.items_by_identifier.get(item.identifier)
        }
        finished = saved.mark_items_done(identifiers=landed_unedited)
        read = PlanManifest(content=self.manifest).without_dependencies(
            identifiers=finished.landed_identifiers
        )
        unapplied = PlanMerge(
            read=PlanVersion(manifest_text=read.text, roadmap_text=self.roadmap_text),
            session=PlanVersion(
                manifest_text=finished.without_landed_items().text,
                roadmap_text=written[PlanDocument.ROADMAP],
            ),
            latest=stored,
        ).unapplied_parts
        if unapplied:
            raise PlanNotWrittenError(
                plan_identifier=self.plan_identifier,
                documents=tuple(dict.fromkeys(part.document for part in unapplied)),
            )
        return stored


# %% saving through the hook script


@dataclass(frozen=True, kw_only=True)
class PlanSaveScript:
    """
    ``save-plan.sh``, saving one plan's documents as edits of the plan as it stood at a
    commit of the personal-notes branch.
    """

    plan_identifier: str
    """
    The plan's id.
    """

    read_at: GitCommit
    """
    The personal-notes commit the edits are made against; a plan that commit lacks is
    saved whole.
    """

    def run(self, *, version: PlanVersion, project_root: Path) -> None:
        """
        Save both documents of *version*.

        :param version: The manifest and roadmap to save.
        :param project_root: The repository to run the script from.
        :raises PlanSaveRefusedError: If the script refuses the documents.
        """
        with tempfile.TemporaryDirectory() as scratch_directory:
            scratch = Path(scratch_directory)
            version.write(directory=scratch)
            saved = subprocess.run(
                Bash.locate(environment=os.environ).command(
                    PluginRoot.locate(environment=os.environ).path_of(
                        location=PlanPluginLocation.PLAN_SAVING_SCRIPT
                    ),
                    self.plan_identifier,
                    PlanSavingOption.MANIFEST,
                    str(scratch / PlanDocument.MANIFEST.value),
                    PlanSavingOption.ROADMAP,
                    str(scratch / PlanDocument.ROADMAP.value),
                    PlanSavingOption.READ_AT,
                    str(self.read_at),
                ),
                cwd=project_root,
                capture_output=True,
                encoding="utf-8",
            )
        if saved.returncode != 0:
            raise PlanSaveRefusedError(detail=saved.stderr.strip())
