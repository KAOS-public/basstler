"""
A whole pull request triaged: its renames and the verdict on each file it changes.
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath

from basstler.git.commit_range import FileVersions
from basstler.locations import FileSuffix
from basstler.progress import ProgressStep, ProgressUnit
from basstler.github.pull_request_changes import (
    PullRequestChanges,
    RestPullRequest,
    StartCommit,
)
from basstler.review_triage.attribute_moves import AttributeMoveDetection
from basstler.review_triage.base_branch_merges import BaseBranchMergeDetection
from basstler.review_triage.checked_expressions import CheckedExpressions
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.pyrefly import Pyrefly
from basstler.review_triage.type_checker import TypeChecker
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
    PythonComparison,
    UnprovenChange,
)
from basstler.review_triage.declaration import DescriptionDeclaration
from basstler.review_triage.detection import MemberRenameDetection, RenameDetection
from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.review_triage.file_moves import FileMoveDetection
from basstler.review_triage.markdown import MarkdownComparison as MarkdownComparison
from basstler.review_triage.member_renames import MemberRenamer
from basstler.review_triage.member_resolver import MemberResolver
from basstler.review_triage.module_moves import ModuleMoveDetection
from basstler.review_triage.plan_replay import PlanReplay
from basstler.review_triage.recorded_plans import PlanRecord
from basstler.review_triage.property_calls import (
    PropertyReadAsMethodCall as PropertyReadAsMethodCall,
)
from basstler.review_triage.reexports import ReexportResolution
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.review_samples import ReviewSample, ReviewSampling
from basstler.review_triage.rule_fixes import RuleFixComparison as RuleFixComparison
from basstler.review_triage.subclass_substitutions import SubclassSubstitutionDetection
from basstler.review_triage.renames import RenameDecisions, RenameMap
from basstler.review_triage.rules import TriageRule
from basstler.class_property import classproperty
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

    samples: tuple[ReviewSample, ...] = ()
    """
    The mechanical files left for review to show a rename.
    """

    viewed_files: frozenset[PurePosixPath] = frozenset()
    """
    The files left out of the triage because the viewer viewed them as they are.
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

    @property
    def files_to_mark_viewed(self) -> tuple[MechanicalFile, ...]:
        """
        The mechanical files not left for review as a sample.
        """
        sampled = {sample.path for sample in self.samples}
        return tuple(
            file for file in self.mechanical_files if file.change.path not in sampled
        )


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
        :return: Whether a reviewer has to read it, with the reasons of the judgment
            that renamed its members when that judgment gave any, else of the others,
            else its first changed line.
        """
        member_renamed_context = replace(self.context, review_reasons=[])
        context = replace(self.context, review_reasons=[])
        kinds = self.member_renamed_changes(
            change=change, context=member_renamed_context
        )
        if kinds is None:
            kinds = self.judged_changes(change=change, context=context)
        if change.previous_path is not None and kinds is not None:
            kinds |= {MechanicalChange.MOVE}
        if not kinds:
            reasons = member_renamed_context.review_reasons or context.review_reasons
            return FileNeedingReview(
                change=change,
                reasons=tuple(dict.fromkeys(reasons))
                or (UnprovenChange.from_file(change=change),),
            )
        return MechanicalFile(change=change, kinds=kinds)

    def triage_each(
        self, *, changes: tuple[FileVersions, ...]
    ) -> tuple[FileVerdict, ...]:
        """
        :param changes: Files the pull request changes.
        :return: :meth:`triage` of each, in their order.
        """
        return tuple(self.triage(change=change) for change in changes)

    def member_renamed_changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> frozenset[ChangeKind] | None:
        """
        :param change: A file the pull request changes.
        :param context: What the judgments may consult, collecting this file's reasons
            for review.
        :return: What its content change consists of once the occurrences in its code,
            or in a Markdown file's python code blocks, proven to refer to a renamed
            member are renamed in its base version, ``None`` when none is or the
            change is not then provably mechanical.
        """
        renamer = context.member_renamer
        if renamer is None or change.base_text is None or change.head_text is None:
            return None
        if change.path.suffix == FileSuffix.MARKDOWN:
            renamed = renamer.renamed_documentation(change=change)
        elif PythonComparison.applies(change=change):
            renamed = renamer.renamed_base(change=change)
        else:
            return None
        if renamed.text == change.base_text:
            return None
        kinds = self.judged_changes(
            change=replace(change, base_text=renamed.text),
            context=replace(
                context.add_renames(added=renamed.respelled_imports),
                optional_prose_renames=renamed.prose_renames,
            ),
        )
        return None if kinds is None else kinds | {MechanicalChange.RENAME}

    def judged_changes(
        self, *, change: FileVersions, context: JudgmentContext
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


@dataclass(frozen=True, kw_only=True)
class ReplayingFileTriager(FileTriager):
    """
    Judges a file a replayed plan changed against the replayed tree instead of the base.
    """

    replay: PlanReplay = field(default_factory=PlanReplay)
    """
    The plans the triaged commits record, replayed on their base.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        """
        :attr:`FileTriager.kinds`, and the replay of a recorded plan.
        """
        return FileTriager.kinds | {MechanicalChange.PLAN_REPLAYED}

    def judged_changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`FileTriager.judged_changes`, judging a text file a replayed plan changed
        against the replayed tree and naming the replay among its kinds.
        """
        if change.is_binary or not self.replay.changes_file(change=change):
            return super().judged_changes(change=change, context=context)
        kinds = frozenset({MechanicalChange.PLAN_REPLAYED})
        if self.replay.reproduces_deletion(change=change):
            return kinds
        judged = super().judged_changes(
            change=self.replay.replayed_version(change=change), context=context
        )
        return None if judged is None else judged | kinds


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
        MemberRenameDetection(),
        ModuleMoveDetection(),
        DefinitionMoveDetection(),
        AttributeMoveDetection(),
        FileMoveDetection(),
        DescriptionDeclaration(),
    )
    """
    The sources of the pull request's renames, a later source outranking an earlier.
    """
    rules: frozenset[TriageRule] = TriageRule.on_by_default
    """
    The rules in force.
    """
    plan_records: tuple[PlanRecord, ...] = ()
    """
    Plans commits applied beyond those their messages record.
    """
    workers: int | None = None
    """
    The most processes judging files at once, ``None`` for one per processor.
    """
    files_per_worker: int = 25
    """
    The fewest files each process judging them is started for; fewer files are judged in
    this process alone.
    """
    files_per_batch: int = 10
    """
    The files a judging process is handed at a time.
    """
    sampling: ReviewSampling | None = None
    """
    Picks the mechanical files left for review to show a rename, ``None`` to leave none.
    """
    type_checker: TypeChecker | None = field(default_factory=Pyrefly)
    """
    Answers the method call receivers whose class basstler's own inference does not
    find, ``None`` to leave them open.
    """

    def triage(
        self,
        *,
        changes: PullRequestChanges,
        judged_paths: frozenset[PurePosixPath] | None = None,
    ) -> TriageOutcome:
        """
        :param changes: A pull request and the files it changes.
        :param judged_paths: The files to judge, ``None`` for all; the renames and moves
            are found in all of them either way.
        :return: The verdict on each file judged, one only merges of the base branch
            changed mechanical without being judged, and one a recorded plan changed
            judged against the plan's replay.
        """
        separated = BaseBranchMergeDetection().separate(changes=changes)
        triager = self.file_triager(changes=separated.own)
        verdicts: dict[PurePosixPath, FileVerdict] = {
            change.path: MechanicalFile(
                change=change, kinds=frozenset({MechanicalChange.BASE_BRANCH_MERGE})
            )
            for change in separated.merged
        }
        verdicts |= self.judged_files(
            triager=triager,
            changes=tuple(
                change
                for change in separated.own.files
                if judged_paths is None or change.path in judged_paths
            ),
        )
        renames = triager.context.renames
        files = tuple(
            verdicts[change.path]
            for change in changes.files
            if judged_paths is None or change.path in judged_paths
        )
        return TriageOutcome(
            pull_request=changes.pull_request,
            renames=renames,
            files=files,
            start=changes.start,
            samples=self.samples(renames=renames, files=files),
        )

    def samples(
        self, *, renames: RenameMap, files: tuple[FileVerdict, ...]
    ) -> tuple[ReviewSample, ...]:
        """
        :param renames: The renames a pull request makes throughout.
        :param files: The verdict on each file judged.
        :return: The mechanical files :attr:`sampling` leaves for review.
        """
        if self.sampling is None:
            return ()
        return self.sampling.samples(renames=renames, files=files)

    def file_triager(self, *, changes: PullRequestChanges) -> ReplayingFileTriager:
        """
        :param changes: A pull request's own changes, those of base branch merges
            aside.
        :return: What judges each of its files, with its renames, moves and
            substitutions, and the replays of the plans its commits record.
        """
        return ReplayingFileTriager(
            context=self.context(changes=changes),
            replay=PlanReplay.from_records(
                records=(
                    *PlanRecord.recorded_in(commits=changes.commits),
                    *self.plan_records,
                ),
                commits=changes.commits,
            ),
        )

    def judged_files(
        self, *, triager: FileTriager, changes: tuple[FileVersions, ...]
    ) -> dict[PurePosixPath, FileVerdict]:
        """
        :param triager: What judges each file.
        :param changes: The files to judge.
        :return: The verdict on each file, by its path, judged by up to :attr:`workers`
            processes at once when there are files enough for more than one.
        """
        batches = [
            changes[start : start + self.files_per_batch]
            for start in range(0, len(changes), self.files_per_batch)
        ]
        worker_count = min(
            self.workers or os.cpu_count() or 1,
            len(changes) // self.files_per_worker,
        )
        verdicts: dict[PurePosixPath, FileVerdict] = {}
        with ProgressStep.JUDGING_FILES.bar(
            total=len(changes), unit=ProgressUnit.FILE
        ) as progress:
            if worker_count <= 1:
                for change in changes:
                    verdicts[change.path] = triager.triage(change=change)
                    progress.update()
                return verdicts
            checked_expressions = triager.context.checked_expressions
            if checked_expressions is not None:
                # Read before the processes start, so the checker runs once for all.
                _ = checked_expressions.class_names
            with ProcessPoolExecutor(worker_count) as pool:
                judging = [
                    pool.submit(triager.triage_each, changes=batch) for batch in batches
                ]
                for judged in as_completed(judging):
                    for verdict in judged.result():
                        verdicts[verdict.change.path] = verdict
                    progress.update(len(judged.result()))
        return verdicts

    def context(self, *, changes: PullRequestChanges) -> JudgmentContext:
        """
        :param changes: A pull request's own changes, without merges of its base branch.
        :return: What its files are judged against: the renames every source of
            :attr:`rename_sources` finds in them, and the definitions they move.
        """
        moves = DefinitionMoveDetection()
        substitutions = SubclassSubstitutionDetection()
        decisions: list[RenameDecisions] = []
        with ProgressStep.FINDING_RENAMES_AND_MOVES.bar(
            total=len((*self.rename_sources, moves, substitutions)),
            unit=ProgressUnit.DETECTION,
        ) as progress:
            for source in self.rename_sources:
                progress.set_postfix_str(source.label)
                decisions.append(source.decisions(changes=changes))
                progress.update()
            renames = RenameMap.from_decisions(decisions=decisions)
            progress.set_postfix_str(moves.label)
            moved_definitions = moves.moved_definitions(
                changes=changes, renames=renames
            )
            progress.update()
            progress.set_postfix_str(substitutions.label)
            substitution_renames = RenameMap.from_decisions(
                decisions=[substitutions.decisions(changes=changes)]
            )
            progress.update()
        base_modules = CommitModules(tree=changes.commits.base_tree)
        head_modules = CommitModules(tree=changes.commits.head_tree)
        base_commit_resolver = MemberResolver(modules=base_modules)
        return JudgmentContext(
            renames=renames,
            base_definitions=DefinitionIndex(search=base_modules),
            moved_definitions=moved_definitions,
            substitutions=substitution_renames,
            rules=self.rules,
            member_renamer=MemberRenamer(
                renames=renames.binding_renames,
                resolver=base_commit_resolver,
            ),
            base_modules=base_modules,
            head_definitions=DefinitionIndex(search=head_modules),
            head_modules=head_modules,
            reexports=ReexportResolution(
                base_commit_resolver=base_commit_resolver,
                head_commit_resolver=MemberResolver(modules=head_modules),
            ),
            checked_expressions=(
                None
                if self.type_checker is None
                else CheckedExpressions.from_changes(
                    changes=changes, checker=self.type_checker
                )
            ),
        )
