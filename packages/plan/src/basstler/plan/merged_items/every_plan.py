"""
Recording the merged items of every plan on a notes branch and dropping the landed ones.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from basstler.git.commands import GitCommandRunner
from basstler.github.exceptions import GitHubRequestFailed
from basstler.github.pull_request_state import ChangedLineCounts, PullRequestRecord
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import PullRequestReference, Repository
from basstler.locations import ProjectLocation
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.personal_notes.branch import NotesBranchWriter, NotesEdit
from basstler.plan.manifest_change import ManifestChange
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.merged_items.plan_items import MergedItems
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan.size_limits import PlanFiles
from basstler.text_file import TextFile

# %% every plan on a notes branch


class MergedItemsCommand(StrEnum):
    """
    The subcommands this command answers besides its default.
    """

    EVERY_PLAN = "every-plan"
    """
    Record the merged items of every plan on the notes branch, and push them.
    """


class MergedItemsLine(StrEnum):
    """
    The parts of the line that says what recording every plan's merged items did.
    """

    NONE = "none - every plan records each merged pull request done"
    """
    No plan had a merged item it did not record done.
    """

    DROPPED = "recorded done and dropped: {items}"
    """
    Names every item dropped, as ``<plan-id>/<item-id>``.
    """

    UNREADABLE = "; not read, so left as they are: {repositories}"
    """
    Names every repository whose pull requests this credential may not read.
    """


@dataclass(kw_only=True)
class MergedItemsSummary:
    """
    What recording every plan's merged items did.
    """

    dropped_items: list[str] = field(default_factory=list)
    """
    Every item dropped as landed, as ``<plan-id>/<item-id>``.
    """

    unreadable_repositories: set[Repository] = field(default_factory=set)
    """
    The repositories whose pull requests could not be read, whose plans' items stay.
    """

    @property
    def line(self) -> str:
        """
        :return: The summary in one line.
        """
        line = (
            MergedItemsLine.DROPPED.format(items=", ".join(self.dropped_items))
            if self.dropped_items
            else MergedItemsLine.NONE.value
        )
        if not self.unreadable_repositories:
            return line
        repositories = ", ".join(sorted(map(str, self.unreadable_repositories)))
        return line + MergedItemsLine.UNREADABLE.format(repositories=repositories)


@dataclass(frozen=True, kw_only=True)
class RepositoryAnswers:
    """
    What a pull request source answered about one repository.
    """

    failure: GitHubRequestFailed | None
    """
    Why the repository cannot be read, ``None`` when it can.
    """

    records: dict[PullRequestReference, PullRequestRecord | None]
    """
    Each asked pull request's record, ``None`` for one the repository does not have.
    """


@dataclass(frozen=True, kw_only=True)
class PrefetchedPullRequests(PullRequestSource):
    """
    Answers from what another source said about every repository, read at the same time.
    """

    source: PullRequestSource
    """
    Where the answers were read from.
    """

    answers: dict[Repository, RepositoryAnswers]
    """
    What :attr:`source` answered about each repository.
    """

    @classmethod
    def read(
        cls, *, source: PullRequestSource, manifests: list[PlanManifest]
    ) -> PrefetchedPullRequests:
        """
        :param source: Where the pull requests are read from.
        :param manifests: The plans whose repositories and pending items are read.
        :return: The answers of *source* about every repository the plans name, each
            repository read at the same time as the others; a read that raises is
            raised, the first in the order the plans list the repositories.
        """
        references: dict[Repository, dict[PullRequestReference, None]] = {}
        for manifest in manifests:
            for repository in manifest.repositories:
                references.setdefault(repository, {})
            for reference in MergedItems(
                manifest=manifest, pull_request_source=source
            ).pending_references.values():
                references[reference.repository][reference] = None
        with ThreadPoolExecutor() as executor:
            reads = {
                repository: executor.submit(
                    cls.read_repository,
                    source=source,
                    repository=repository,
                    references=pending,
                )
                for repository, pending in references.items()
            }
            return cls(
                source=source,
                answers={
                    repository: read.result() for repository, read in reads.items()
                },
            )

    @staticmethod
    def read_repository(
        *,
        source: PullRequestSource,
        repository: Repository,
        references: dict[PullRequestReference, None],
    ) -> RepositoryAnswers:
        """
        :param source: Where the pull requests are read from.
        :param repository: The repository.
        :param references: The pull requests of it to look up.
        :return: What *source* says of the repository and of those pull requests.
        """
        failure = source.read_failure_of(repository=repository)
        return RepositoryAnswers(
            failure=failure,
            records={
                reference: source.pull_request(reference=reference)
                for reference in references
            },
        )

    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        """:meth:`PullRequestSource.pull_request`, from what :attr:`source` answered."""
        return self.answers[reference.repository].records[reference]

    def read_failure_of(self, *, repository: Repository) -> GitHubRequestFailed | None:
        """:meth:`PullRequestSource.read_failure_of`, from what :attr:`source` answered."""
        return self.answers[repository].failure

    def issue_url(self, *, repository: Repository, number: int) -> str | None:
        """:meth:`PullRequestSource.issue_url`, asked of :attr:`source`."""
        return self.source.issue_url(repository=repository, number=number)

    def merged_since(
        self, *, repository: Repository, moment: datetime
    ) -> dict[PullRequestReference, PullRequestRecord] | None:
        """:meth:`PullRequestSource.merged_since`, asked of :attr:`source`."""
        return self.source.merged_since(repository=repository, moment=moment)

    def changed_line_counts(
        self, *, reference: PullRequestReference
    ) -> ChangedLineCounts | None:
        """:meth:`PullRequestSource.changed_line_counts`, asked of :attr:`source`."""
        return self.source.changed_line_counts(reference=reference)


@dataclass(kw_only=True)
class MergedItemsInEveryPlan(NotesEdit):
    """
    Records every plan's newly merged items done and saves that plan without its landed
    items; a pull request it cannot read stops it before anything is changed.
    """

    pull_request_source: PullRequestSource
    """
    Where the items' pull requests are read from.
    """

    summary: MergedItemsSummary = field(default_factory=MergedItemsSummary)
    """
    What the latest :meth:`apply` did.
    """

    def apply(self, *, root: Path) -> None:
        summary = MergedItemsSummary()
        plans_root = root / ProjectLocation.PLANS
        landed_identifiers = {}
        manifests = {
            manifest_path: PlanManifest.from_file(path=manifest_path)
            for manifest_path in sorted(plans_root.glob(f"*/{PlanDocument.MANIFEST}"))
        }
        pull_requests = PrefetchedPullRequests.read(
            source=self.pull_request_source, manifests=list(manifests.values())
        )
        for manifest_path, manifest in manifests.items():
            summary.unreadable_repositories.update(
                repository
                for repository in manifest.repositories
                if pull_requests.read_failure_of(repository=repository) is not None
            )
            merged_items = MergedItems(
                manifest=manifest, pull_request_source=pull_requests
            )
            if merged_items.items:
                recorded = merged_items.recorded_manifest
                landed_identifiers[manifest_path] = recorded.landed_identifiers
        self.summary = summary
        if not landed_identifiers:
            return
        for manifest_path, identifiers in landed_identifiers.items():
            # Saving an earlier plan may have released dependencies of this one.
            written_text = TextFile(path=manifest_path).read()
            written = PlanManifest.from_yaml(text=written_text, path=manifest_path)
            ManifestChange(
                written_text=written_text,
                changed_manifest=written.mark_items_done(identifiers=identifiers),
            ).write(path=manifest_path)
            summary.dropped_items.extend(
                f"{written.identifier}/{identifier}"
                for identifier in sorted(identifiers)
            )
            self.save_without_landed_items(plan_directory=manifest_path.parent)
        index = root / ProjectLocation.PLAN_BRANCH_INDEX
        index.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=index).write(
            text=BranchIndex(
                scratch_directory=root,
                plans_directory=ProjectLocation.PLANS,
                manifest_filename=PlanDocument.MANIFEST,
            ).render()
        )

    @staticmethod
    def save_without_landed_items(*, plan_directory: Path) -> None:
        """
        Save the plan in *plan_directory* again through :meth:`PlanFiles.stage`, which
        leaves out its landed items and removes the plan once none are left.

        :param plan_directory: The plan's own directory on the notes branch.
        """
        destination = PlanFiles(
            manifest=plan_directory / PlanDocument.MANIFEST,
            roadmap=plan_directory / PlanDocument.ROADMAP,
        )
        # stage reads its source while it writes its destination, so it saves a copy.
        with tempfile.TemporaryDirectory() as copy_directory:
            copy = PlanFiles(
                manifest=Path(copy_directory) / PlanDocument.MANIFEST,
                roadmap=Path(copy_directory) / PlanDocument.ROADMAP,
            )
            shutil.copyfile(destination.manifest, copy.manifest)
            TextFile(path=copy.roadmap).write(
                text=TextFile(path=destination.roadmap).read()
                if destination.roadmap.exists()
                else ""
            )
            copy.stage(destination=destination)

    def record_on_notes_branch(
        self, *, project_root: Path, push_attempts: int, has_fetched_notes: bool
    ) -> str:
        """
        Apply this edit to the latest notes branch of *project_root* and push it.

        :param project_root: The clone whose settings say where the notes are.
        :param push_attempts: How many pushes to make before giving up on a branch that
            keeps moving.
        :param has_fetched_notes: Whether the clone holds notes fetched just now, so
            they are fetched again only after a rejected push.
        :raises NotesPushRejectedError: If every push was rejected.
        :return: The line saying what was recorded.
        """
        branch = PersonalNotesBranch(
            location=PersonalNotesLocation.resolve(
                project_root=project_root, environment=os.environ
            ),
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=project_root
            ),
        )
        NotesBranchWriter(
            branch=branch,
            push_attempts=push_attempts,
            has_fetched_notes=has_fetched_notes,
        ).write(edit=self, message="Record merged plan items")
        return self.summary.line
