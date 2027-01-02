"""
A pull request's change split into a commit making only changes the triage proves
mechanical and one making every other change, so a reviewer reads only the second.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import PurePosixPath

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.git_option import GitOption
from basstler.git.commands import (
    CommitLease,
    GitCommandRunner,
    HasGitCommandRunner,
    ProposedPush,
)
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.git_reference import ReferenceNamespace
from basstler.git_subcommand import GitSubcommand
from basstler.github.constants import MaintenanceText
from basstler.github.pull_request_changes import PullRequestChanges, RestPullRequest
from basstler.github.pull_request_description import PullRequestDescription
from basstler.github.repository import PullRequestReference
from basstler.render_common import TemplatePage
from basstler.review_triage.comparison import MechanicalFile, PythonComparison
from basstler.review_triage.exceptions import BaseBranchMergedError, UnprovenSplitError
from basstler.review_triage.locations import ReviewTriageLocation
from basstler.review_triage.moved_definitions import MovedDefinition, MovedDefinitions
from basstler.review_triage.python_source import LineSpan, PythonSource
from basstler.review_triage.source_renaming import SourceRenaming
from basstler.review_triage.statement_merge import StatementMerge
from basstler.review_triage.triage import (
    FileTriager,
    PullRequestTriager,
    TriageOutcome,
)

# %% the files of the mechanical commit


@dataclass(kw_only=True)
class MechanicalFiles:
    """
    What a mechanical commit changes in the commit it follows, collected file by file.
    """

    texts: dict[PurePosixPath, str] = field(default_factory=dict)
    """
    The text of each file written, by path, without its final newline.
    """

    copied: set[PurePosixPath] = field(default_factory=set)
    """
    The files taken byte for byte from the pull request's head commit.
    """

    left: set[PurePosixPath] = field(default_factory=set)
    """
    The paths a file was deleted at or moved away from.
    """

    @property
    def removed(self) -> frozenset[PurePosixPath]:
        """
        The paths the commit holds no file at any more: those left that no other file
        takes.
        """
        return frozenset(self.left - self.copied - self.texts.keys())

    @property
    def is_empty(self) -> bool:
        """
        Whether the commit would change nothing.
        """
        return not (self.texts or self.copied or self.left)


@dataclass(frozen=True, kw_only=True)
class MechanicalTree:
    """
    The files of a pull request's change once only its mechanical changes are made: each
    mechanical file in its head version, and every other file with each of its statement
    changes the triage proves mechanical.
    """

    changes: PullRequestChanges
    """
    The pull request's whole change.
    """

    triager: FileTriager
    """
    Judges each file with the pull request's renames and moves.
    """

    @property
    def moved(self) -> MovedDefinitions:
        """
        The definitions the pull request moves between modules.
        """
        return self.triager.context.moved_definitions

    def files(self) -> MechanicalFiles:
        """
        :return: The files the mechanical changes change.
        """
        files = MechanicalFiles()
        for change in self.changes.files:
            if isinstance(self.triager.triage(change=change), MechanicalFile):
                self.take_head_version(files=files, change=change)
                continue
            text = self.mechanical_text(change=change)
            if text is None or (
                text == change.texts.base and change.previous_path is None
            ):
                continue
            if change.previous_path is not None:
                files.left.add(change.previous_path)
            files.texts[change.path] = text
        return files

    def take_head_version(
        self, *, files: MechanicalFiles, change: FileVersions
    ) -> None:
        """
        Take a changed file's head version: its removal, or its move and content.

        :param files: Where it is taken into.
        :param change: The changed file.
        """
        if change.previous_path is not None:
            files.left.add(change.previous_path)
        if self.changes.commits.trees.head.holds(path=change.path):
            files.copied.add(change.path)
        else:
            files.left.add(change.path)

    def mechanical_text(self, *, change: FileVersions) -> str | None:
        """
        :param change: A file whose change is not mechanical as a whole.
        :return: Its version making only the mechanical changes, ``None`` when it has
            none.
        """
        start = self.start_text(change=change)
        if (
            start is None
            or change.texts.head is None
            or change.path.suffix not in PythonComparison.suffixes
            or not PythonSource.every_version_parses(
                change=replace(change, texts=replace(change.texts, base=start))
            )
        ):
            return start
        merge = StatementMerge(triager=self.triager, change=change)
        for candidate in self.renamed_starts(change=change, start=start):
            if merge.is_mechanical(text=candidate):
                return merge.merged_text(start=candidate)
        return change.texts.base

    def renamed_starts(self, *, change: FileVersions, start: str) -> tuple[str, ...]:
        """
        :param change: A changed Python file.
        :param start: Its text once definitions moved.
        :return: That text with every rename applied, with only those of the names
            proven to refer to a renamed member, and as it is.
        """
        context = self.triager.context
        members_renamed = start
        if context.member_renamer is not None:
            members_renamed = context.member_renamer.renamed_base(
                change=replace(change, texts=replace(change.texts, base=start))
            ).text
        all_renamed = SourceRenaming(
            source=PythonSource.from_text(text=members_renamed),
            renames=context.renames,
        ).renamed_text()
        return all_renamed, members_renamed, start

    def start_text(self, *, change: FileVersions) -> str | None:
        """
        :param change: A changed file.
        :return: Its base version with the definitions leaving it cut and those
            arriving at it pasted, ``None`` when it has no base version and none arrive.
        """
        base_path = change.previous_path or change.path
        text = (
            self.cut(path=base_path)
            if self.moved.leaving(path=base_path)
            else change.texts.base
        )
        if not self.moved.arriving_at(path=change.path):
            return text
        return self.pasted(change=change, start=text or "")

    def cut(self, *, path: PurePosixPath) -> str:
        """
        :param path: A module definitions move out of, in the base commit.
        :return: Its base version without them and the blank lines above each, and
            without its final newline.
        """
        leaving = self.moved.leaving(path=path)
        kept = leaving[0].source.without(
            spans=tuple(
                self.span_with_blank_lines_above(moved=each) for each in leaving
            )
        )
        return kept.text.removesuffix("\n")

    def pasted(self, *, change: FileVersions, start: str) -> str:
        """
        :param change: The change of a module definitions move into.
        :param start: Its text before they arrive.
        :return: That text followed by each arriving definition's base version, under
            its new name, in the order the head version holds them, two blank lines
            apart, without its final newline.
        """
        head = PythonSource.from_text(text=change.texts.head or "")
        arriving = sorted(
            self.moved.arriving_at(path=change.path),
            key=lambda moved: head.definition_span(name=moved.new_name).lower,
        )
        definitions = [
            source.lines_of(
                span=source.definition_span(name=moved.name_in(source_version=source))
            ).removesuffix("\n")
            for moved in arriving
            for source in (self.triager.context.source_left_by(definition=moved),)
        ]
        return "\n\n\n".join([start, *definitions] if start else definitions)

    @staticmethod
    def span_with_blank_lines_above(*, moved: MovedDefinition) -> LineSpan:
        """
        :param moved: A moved definition.
        :return: Its lines in the module it left, with the blank lines right above it.
        """
        source = moved.source
        span = source.definition_span(name=moved.old_name)
        first = span.lower
        while first > 1 and not source.lines[first - 2].strip():
            first -= 1
        return LineSpan(lower=first, upper=span.upper)


# %% the summary


@dataclass(frozen=True, kw_only=True)
class MechanicalSummary(TemplatePage):
    """
    The Markdown summary of the renames, moves and files a mechanical commit changes.
    """

    @classproperty
    def template(cls) -> str:
        return ReviewTriageLocation.MECHANICAL_SUMMARY_TEMPLATE.name

    def render(self, *, outcome: TriageOutcome) -> str:
        """
        :param outcome: The triage proving a mechanical commit mechanical.
        :return: The summary.
        """
        return self.render_template(outcome=outcome).strip()


# %% the split


@dataclass(frozen=True, kw_only=True)
class MechanicalSplit:
    """
    A pull request's change as two commits on the commit its triage starts from: one
    making its mechanical changes, then one making every other change and holding its
    head's tree.
    """

    pull_request: RestPullRequest
    """
    The pull request split.
    """

    mechanical_commit: GitCommit
    """
    The commit making its mechanical changes.
    """

    remaining_commit: GitCommit
    """
    The commit making every other change, whose tree is the pull request's head tree.
    """

    outcome: TriageOutcome = field(compare=False)
    """
    The triage proving :attr:`mechanical_commit` mechanical.
    """

    def description(self, *, reference: PullRequestReference) -> str:
        """
        :param reference: The pull request, on the repository it is opened on.
        :return: Its description with the summary of the mechanical commit as its
            mechanical changes section, replacing any section already there.
        """
        remaining_url = reference.commit_url(commit=self.remaining_commit)
        content = (
            f"{self.mechanical_commit} makes only changes `basstler "
            f"review-triage` proves mechanical; review [the remaining changes]"
            f"({remaining_url}).\n\n"
            f"{MechanicalSummary().render(outcome=self.outcome)}"
        )
        return PullRequestDescription(text=self.pull_request.description).add_section(
            heading=MaintenanceText.MECHANICAL_CHANGES_HEADING, content=content
        )

    def publish(self, *, git: GitCommandRunner, location: str) -> None:
        """
        Replace the pull request's branch with the split.

        :param git: The checkout holding the split.
        :param location: The remote or URL of the repository holding the branch.
        :raises GitCommandFailed: If git refuses, as when the branch has moved since the
            pull request was read.
        """
        head = self.pull_request.tips.head
        reference = f"{ReferenceNamespace.BRANCHES}/{head.branch}"
        git.push(
            proposed=ProposedPush(
                remote=location,
                refspec=f"{self.remaining_commit}:{reference}",
                lease=CommitLease(reference=reference, commit=head.commit),
            )
        ).raise_if_failed()


@dataclass(frozen=True, kw_only=True)
class MechanicalSplitter(HasGitCommandRunner):
    """
    Splits pull requests whose commits a checkout holds into their mechanical changes
    and the rest, proving the first commit mechanical.
    """

    triager: PullRequestTriager = field(default_factory=PullRequestTriager)
    """
    Judges the files and proves the mechanical commit mechanical.
    """

    def split(self, *, changes: PullRequestChanges) -> MechanicalSplit | None:
        """
        :param changes: A pull request's change since the commit its triage starts
            from.
        :return: Its split, dated as its head commit so the same pull request always
            splits into the same commits; ``None`` when its change is wholly
            mechanical or has nothing mechanical.
        :raises BaseBranchMergedError: If the base branch was merged into it since that
            commit.
        :raises UnprovenSplitError: If the mechanical commit changes a file the triage
            cannot prove mechanical.
        """
        self.refuse_merged_base(changes=changes)
        triager = self.triager.file_triager(changes=changes)
        files = MechanicalTree(changes=changes, triager=triager).files()
        if files.is_empty:
            return None
        draft = self.draft(changes=changes, files=files)
        head = changes.commits.end_commits.head
        head_tree = self.git.tree_of(revision=head)
        mechanical_tree = self.git.tree_of(revision=draft)
        start_tree = self.git.tree_of(revision=changes.commits.end_commits.base)
        if mechanical_tree in (head_tree, start_tree):
            return None
        outcome = self.prove(changes=changes, mechanical_commit=draft, triager=triager)
        number = changes.pull_request.number
        date = self.committer_date(commit=head)
        mechanical_commit = self.git.commit_tree(
            tree_hash=mechanical_tree,
            parents=(changes.commits.end_commits.base,),
            message=f"Make the mechanical changes of #{number}\n\n"
            f"{MechanicalSummary().render(outcome=outcome)}",
            date=date,
        )
        remaining_commit = self.git.commit_tree(
            tree_hash=head_tree,
            parents=(mechanical_commit,),
            message=f"Make the changes of #{number} beyond the mechanical ones\n\n"
            f"Its tree is that of the former head {head}.",
            date=date,
        )
        return MechanicalSplit(
            pull_request=changes.pull_request,
            mechanical_commit=mechanical_commit,
            remaining_commit=remaining_commit,
            outcome=outcome,
        )

    def refuse_merged_base(self, *, changes: PullRequestChanges) -> None:
        """
        :param changes: A pull request's change.
        :raises BaseBranchMergedError: If the base branch was merged into it since the
            commit its change starts from.
        """
        base_branch = changes.pull_request.tips.base.commit
        start = changes.commits.end_commits.base
        head = changes.commits.end_commits.head
        if self.git.merge_base(first=base_branch, second=start) != self.git.merge_base(
            first=base_branch, second=head
        ):
            raise BaseBranchMergedError(
                pull_request=changes.pull_request.number, start=start
            )

    def draft(
        self, *, changes: PullRequestChanges, files: MechanicalFiles
    ) -> GitCommit:
        """
        :param changes: A pull request's change.
        :param files: What its mechanical changes change.
        :return: An unpublished commit making them, on the commit the change starts
            from.
        """
        return self.git.commit_files(
            parent=changes.commits.end_commits.base,
            files={path.as_posix(): text for path, text in files.texts.items()},
            message="Make the mechanical changes",
            removed_paths=[path.as_posix() for path in files.removed],
            copied_files=dict.fromkeys(files.copied, changes.commits.end_commits.head),
        )

    def committer_date(self, *, commit: GitCommit) -> datetime:
        """
        :param commit: A commit.
        :return: When it was committed.
        """
        return datetime.fromisoformat(
            self.git.run(
                GitSubcommand.LOG,
                GitOption.NO_SHOW_SIGNATURE,
                GitOption.ONE_COMMIT,
                GitOption.COMMITTER_DATE_FORMAT,
                commit.object_hash,
            )
        )

    @staticmethod
    def prove(
        *,
        changes: PullRequestChanges,
        mechanical_commit: GitCommit,
        triager: FileTriager,
    ) -> TriageOutcome:
        """
        :param changes: A pull request's change.
        :param mechanical_commit: A commit making its mechanical changes, on the commit
            its change starts from.
        :param triager: Judges files with the pull request's renames and moves.
        :return: The triage of every file the commit changes.
        :raises UnprovenSplitError: If the triage leaves any of them for review.
        """
        mechanical = CommitRange(
            git=changes.commits.git,
            end_commits=BaseAndHead(
                base=changes.commits.end_commits.base, head=mechanical_commit
            ),
        )
        outcome = TriageOutcome(
            pull_request=changes.pull_request,
            renames=triager.context.renames,
            files=triager.triage_each(changes=mechanical.file_versions()),
            start=changes.start,
        )
        if outcome.files_needing_review:
            raise UnprovenSplitError(
                pull_request=changes.pull_request.number,
                files=tuple(file.change.path for file in outcome.files_needing_review),
            )
        return outcome
