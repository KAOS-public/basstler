"""
A whole pull request triaged: its renames and the verdict on each file it changes.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from basstler.github.pull_request_changes import (
    PullRequestChanges,
    RestPullRequest,
    StartCommit,
)
from basstler.review_triage.base_branch_merges import BaseBranchMergeDetection
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.comparison import (
    ChangeKind,
    ChangeKindDetector,
    ChangeKinds,
    FileJudgment,
    FileNeedingReview,
    FileVerdict,
    JudgmentContext,
    MechanicalChange,
    MechanicalFile,
)
from basstler.review_triage.declaration import DescriptionDeclaration
from basstler.review_triage.detection import RenameDetection
from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.review_triage.file_moves import FileMoveDetection
from basstler.review_triage.markdown import MarkdownComparison as MarkdownComparison
from basstler.review_triage.module_moves import ModuleMoveDetection
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.review_samples import ReviewSampling
from basstler.review_triage.subclass_substitutions import SubclassSubstitutionDetection
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.rules import TriageRule
from basstler.class_property import classproperty
from basstler.git.commit_range import FileVersions
from basstler.review_triage.definitions import DefinitionIndex

# %% the outcome


@dataclass(frozen=True, kw_only=True)
class TriageOutcome:
    """
    Which of a pull request's files a reviewer has to read.
    """

    pull_request: RestPullRequest
    """
    The pull request triaged.
    """

    renames: RenameMap
    """
    The renames applied in judging its files.
    """

    files: tuple[FileVerdict, ...]
    """
    The verdict on each file it changes.
    """

    start: StartCommit
    """
    The commit its changes were triaged from, and why.
    """

    @property
    def mechanical_files(self) -> tuple[MechanicalFile, ...]:
        """
        The files a reviewer need not read.
        """
        return tuple(file for file in self.files if isinstance(file, MechanicalFile))

    @property
    def files_needing_review(self) -> tuple[FileNeedingReview, ...]:
        """
        The files a reviewer has to read.
        """
        return tuple(file for file in self.files if isinstance(file, FileNeedingReview))


# %% judging a file


@dataclass(frozen=True, kw_only=True)
class FileTriager(ChangeKindDetector):
    """
    Judges each changed file by the most specific :class:`FileJudgment` applying to it;
    a file none applies to is mechanical only when its content is unchanged.
    """

    context: JudgmentContext
    """
    What the judgments may consult about the pull request.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return frozenset({MechanicalChange.MOVE, MechanicalChange.SUBCLASS_SUBSTITUTED})

    def triage(self, *, change: FileVersions) -> FileVerdict:
        """
        :param change: A file the pull request changes.
        :return: Whether a reviewer has to read it.
        """
        context = replace(self.context, review_reasons=[])
        kinds = self.judged_changes(change=change, context=context)
        if change.previous_path is not None and kinds is not None:
            kinds |= {MechanicalChange.MOVE}
        if not kinds:
            return FileNeedingReview(
                change=change, reasons=tuple(dict.fromkeys(context.review_reasons))
            )
        return MechanicalFile(change=change, kinds=kinds)

    @staticmethod
    def judged_changes(
        *, change: FileVersions, context: JudgmentContext
    ) -> frozenset[ChangeKind] | None:
        """
        :param change: A file the pull request changes.
        :param context: What the judgments may consult, collecting this file's reasons
            for review.
        :return: What its content change consists of, ``None`` when it needs
            review.
        """
        if change.head_text is not None and change.base_text == change.head_text:
            return ChangeKind.no_change
        judgment_class = FileJudgment.most_applicable(change=change)
        if judgment_class is None:
            return None
        judgment = judgment_class()
        kinds = judgment.changes(change=change, context=context)
        substituted_class = context.substitutions.word_pattern
        if (
            kinds is not None
            or substituted_class is None
            or not substituted_class.search(change.base_text or "")
        ):
            return kinds
        substituted = judgment.changes(change=change, context=context.substituted)
        if substituted is None:
            return None
        return substituted - {MechanicalChange.RENAME} | {
            MechanicalChange.SUBCLASS_SUBSTITUTED
        }


# %% triaging


@dataclass(frozen=True, kw_only=True)
class PullRequestTriager(ChangeKindDetector):
    """
    Triages a pull request with a configurable set of rename sources, each file by the
    most specific :class:`FileJudgment` applying to it.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return frozenset({MechanicalChange.BASE_BRANCH_MERGE})

    rename_sources: tuple[RenameSource, ...] = (
        RenameDetection(),
        ModuleMoveDetection(),
        DefinitionMoveDetection(),
        FileMoveDetection(),
        DescriptionDeclaration(),
    )
    """
    The sources of the pull request's renames, a later source outranking an earlier.
    """
    rules: frozenset[TriageRule] = frozenset()
    """
    The opt-in rules in force.
    """
    sampling: ReviewSampling | None = None
    """
    Picks the mechanical files left for review to show a rename, ``None`` to leave none.
    """

    def triage(self, *, changes: PullRequestChanges) -> TriageOutcome:
        """
        :param changes: A pull request and the files it changes.
        :return: The verdict on each of its files, a file only merges of the base branch
            changed mechanical without being judged.
        """
        separated = BaseBranchMergeDetection().separate(changes=changes)
        own_changes = separated.own
        renames = RenameMap.from_decisions(
            decisions=(
                source.decisions(changes=own_changes) for source in self.rename_sources
            )
        )
        base_definitions = DefinitionIndex(
            search=CommitModules(tree=own_changes.commits.base_tree)
        )
        triager = FileTriager(
            context=JudgmentContext(
                renames=renames,
                base_definitions=base_definitions,
                moved_definitions=DefinitionMoveDetection().moved_definitions(
                    changes=own_changes, renames=renames
                ),
                substitutions=RenameMap.from_decisions(
                    decisions=[
                        SubclassSubstitutionDetection().decisions(changes=own_changes)
                    ]
                ),
                rules=self.rules,
            ),
        )
        verdicts: dict[PurePosixPath, FileVerdict] = {
            change.path: MechanicalFile(
                change=change, kinds=frozenset({MechanicalChange.BASE_BRANCH_MERGE})
            )
            for change in separated.merged
        } | {change.path: triager.triage(change=change) for change in own_changes.files}
        return TriageOutcome(
            pull_request=changes.pull_request,
            renames=renames,
            files=tuple(verdicts[change.path] for change in changes.files),
            start=changes.start,
        )
