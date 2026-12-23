"""
The debt a change adds, removes and leaves in the definitions it touches.
"""

from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.code_rules.checker import CheckedFile
from basstler.code_rules.debt.outline import CodeMeaning, SourceOutline
from basstler.code_rules.debt.rule import CountedFiles, DebtRule
from basstler.code_rules.debt.scan import DirectoryScan, PlacedViolation, RuleChecks
from basstler.code_rules.debt.snapshot import CommitSnapshot
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange, FileChange
from basstler.text_file import TextFile

# %% the two versions of the changed files


@dataclass(frozen=True, kw_only=True)
class CommitSources:
    """
    The changed files as one of the two commits holds them.
    """

    directory: Path
    """
    The directory holding the commit's files.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The changed files the commit has.
    """

    @cached_property
    def outlines(self) -> dict[PurePosixPath, SourceOutline]:
        """
        The outlines read so far, by file.
        """
        return {}

    def outline(self, *, path: PurePosixPath) -> SourceOutline:
        """
        :return: The outline of one of :attr:`paths` that is valid Python.
        """
        if path not in self.outlines:
            self.outlines[path] = SourceOutline(
                source=TextFile(path=self.directory / path).read()
            )
        return self.outlines[path]

    @cached_property
    def meanings(self) -> dict[PlacedViolation, CodeMeaning]:
        """
        The answers of :meth:`meaning_around` so far.
        """
        return {}

    def meaning_around(self, *, violation: PlacedViolation) -> CodeMeaning:
        """
        :return: What the definition holding the violation says, or its module.
        """
        if violation not in self.meanings:
            self.meanings[violation] = self.read_meaning_around(violation=violation)
        return self.meanings[violation]

    @cached_property
    def statements(self) -> dict[PlacedViolation, CodeMeaning]:
        """
        The answers of :meth:`statement_of` so far.
        """
        return {}

    def statement_of(self, *, violation: PlacedViolation) -> CodeMeaning:
        """
        :return: What the statement on the violation's line says.
        """
        if violation not in self.statements:
            self.statements[violation] = self.outline(path=violation.path).meaning_at(
                first_line=violation.line, last_line=violation.line
            )
        return self.statements[violation]

    def read_meaning_around(self, *, violation: PlacedViolation) -> CodeMeaning:
        """
        :return: :meth:`meaning_around`, read from the file.
        """
        if not violation.path.match(CheckedFile.PYTHON_SOURCE):
            return CodeMeaning(words=())
        outline = self.outline(path=violation.path)
        around = outline.definition_around(line=violation.line)
        return CodeMeaning.from_node(
            node=outline.module if around is None else around.node
        )


# %% matching


@dataclass(kw_only=True)
class ViolationMatching:
    """
    Pairs the violations of two commits, leaving the ones only one of them has.
    """

    unmatched_base: list[PlacedViolation]
    """
    The base's violations not paired yet.
    """

    unmatched_head: list[PlacedViolation]
    """
    The head's violations not paired yet.
    """

    carried: list[PlacedViolation]
    """
    The head's violations paired with one of the base.
    """

    def pair_equal(
        self,
        *,
        base_key: Callable[[PlacedViolation], Hashable],
        head_key: Callable[[PlacedViolation], Hashable],
    ) -> None:
        """
        Pair what has the same key, one to one, in the order of the files.

        :param base_key: What a violation of the base is known by.
        :param head_key: What a violation of the head is known by.
        """
        waiting: dict[Hashable, list[PlacedViolation]] = defaultdict(list)
        for violation in self.unmatched_base:
            waiting[base_key(violation)].append(violation)
        left = []
        for violation in self.unmatched_head:
            candidates = waiting[head_key(violation)]
            if not candidates:
                left.append(violation)
                continue
            candidates.pop(0)
            self.carried.append(violation)
        self.unmatched_head = left
        self.unmatched_base = sorted(
            violation for candidates in waiting.values() for violation in candidates
        )

    def pair_similar(
        self,
        *,
        similarity: Callable[[PlacedViolation, PlacedViolation], float],
        least_similarity: float,
    ) -> None:
        """
        Pair violations of one rule in definitions that are mostly alike, the most alike
        first.

        :param similarity: How alike the definitions of a base and a head violation are,
            from 0 to 1.
        :param least_similarity: The least that still pairs them.
        """
        scored = [
            (score, base, head)
            for base in self.unmatched_base
            for head in self.unmatched_head
            if base.rule == head.rule
            and (score := similarity(base, head)) >= least_similarity
        ]
        for _, base, head in sorted(scored, reverse=True):
            if base in self.unmatched_base and head in self.unmatched_head:
                self.unmatched_base.remove(base)
                self.unmatched_head.remove(head)
                self.carried.append(head)


# %% the result


@dataclass(frozen=True, kw_only=True)
class DebtComparison:
    """
    What a change does to the debt of every rule.
    """

    added: tuple[PlacedViolation, ...]
    """
    The violations only the head has.
    """

    removed: tuple[PlacedViolation, ...]
    """
    The violations only the base has.
    """

    left_in_touched_definitions: tuple[PlacedViolation, ...]
    """
    The violations both have, in a function or class the change modified.
    """

    base_violations: tuple[PlacedViolation, ...]
    """
    Every violation of the base in the changed files.
    """

    head_violations: tuple[PlacedViolation, ...]
    """
    Every violation of the head in the changed files.
    """

    @classmethod
    def from_commits(
        cls,
        *,
        git: GitCommandRunner,
        base: str,
        head: str,
        checks: RuleChecks,
        worker_count: int = os.cpu_count() or 1,
        counted_files: CountedFiles | None = None,
    ) -> DebtComparison:
        """
        :param git: The checkout holding both commits.
        :param base: The commit the change starts from.
        :param head: The commit the change ends at.
        :param checks: The rules to look for besides ruff's.
        :param worker_count: How many processes share the work.
        :param counted_files: The files debt is counted in.
        :return: What the change does to the debt.
        """
        counted = counted_files or CountedFiles()
        changes = CommitRange(
            git=git, base_commit=base, head_commit=head
        ).file_changes()
        with (
            CommitSnapshot(git=git, commit=base) as base_directory,
            CommitSnapshot(git=git, commit=head) as head_directory,
        ):
            return ChangedSources(
                base=CommitSources(
                    directory=base_directory,
                    paths=cls.scanned_paths(
                        directory=base_directory,
                        paths=[
                            change.previous_path or change.path for change in changes
                        ],
                        counted_files=counted,
                    ),
                ),
                head=CommitSources(
                    directory=head_directory,
                    paths=cls.scanned_paths(
                        directory=head_directory,
                        paths=[change.path for change in changes],
                        counted_files=counted,
                    ),
                ),
                changes=changes,
                checks=checks,
                worker_count=worker_count,
            ).compared()

    @staticmethod
    def scanned_paths(
        *,
        directory: Path,
        paths: Sequence[PurePosixPath],
        counted_files: CountedFiles,
    ) -> tuple[PurePosixPath, ...]:
        """
        :param directory: The files of a commit.
        :return: Those of *paths* the commit has, a checker reads and debt is counted in.
        """
        return tuple(
            sorted(
                path
                for path in paths
                if any(path.match(kind) for kind in CheckedFile)
                and counted_files.count_in(path=path)
                and (directory / path).is_file()
                and not (directory / path).is_symlink()
            )
        )


@dataclass(frozen=True, kw_only=True)
class ChangedSources:
    """
    The changed files of two commits, compared by the violations in them.
    """

    base: CommitSources
    """
    The files as the base has them.
    """

    head: CommitSources
    """
    The files as the head has them.
    """

    changes: tuple[FileChange, ...]
    """
    What git says changed.
    """

    checks: RuleChecks
    """
    The rules to look for besides ruff's.
    """

    worker_count: int
    """
    How many processes share the work.
    """

    least_similarity: float = 0.5
    """
    How alike two pieces of code must be to count as one that was renamed and edited.
    """

    @cached_property
    def head_path_by_base_path(self) -> Mapping[PurePosixPath, PurePosixPath]:
        """
        Where each moved file of the base is in the head.
        """
        return {
            change.previous_path: change.path
            for change in self.changes
            if change.previous_path is not None
        }

    def scan_of(self, *, sources: CommitSources) -> DirectoryScan:
        """
        :return: The scan of the changed files of one commit.
        """
        return DirectoryScan(
            directory=sources.directory,
            paths=sources.paths,
            checks=self.checks.in_directory(directory=sources.directory),
            worker_count=self.worker_count,
        )

    @cached_property
    def base_scan(self) -> DirectoryScan:
        """
        The scan of the base's files.
        """
        return self.scan_of(sources=self.base)

    def compared(self) -> DebtComparison:
        """
        :return: What the change does to the debt.
        """
        base_violations = self.base_scan.violations()
        head_violations = self.scan_of(sources=self.head).violations()
        matching = self.matched(
            base_violations=base_violations, head_violations=head_violations
        )
        return DebtComparison(
            added=tuple(sorted(matching.unmatched_head)),
            removed=tuple(sorted(matching.unmatched_base)),
            left_in_touched_definitions=tuple(
                sorted(
                    violation
                    for violation in matching.carried
                    if self.is_in_touched_definition(violation=violation)
                )
            ),
            base_violations=base_violations,
            head_violations=head_violations,
        )

    def matched(
        self,
        *,
        base_violations: Sequence[PlacedViolation],
        head_violations: Sequence[PlacedViolation],
    ) -> ViolationMatching:
        """
        :return: The violations paired from the surest evidence to the weakest: the same
            code in the same place, the same code elsewhere, the same definition, a
            definition mostly alike.
        """
        matching = ViolationMatching(
            unmatched_base=list(base_violations),
            unmatched_head=list(head_violations),
            carried=[],
        )
        matching.pair_equal(
            base_key=lambda violation: (
                self.place_in_head(violation=violation),
                violation.code_digest,
            ),
            head_key=lambda violation: (
                self.place(violation=violation, path=violation.path),
                violation.code_digest,
            ),
        )
        matching.pair_equal(
            base_key=lambda violation: (violation.rule, violation.code_digest),
            head_key=lambda violation: (violation.rule, violation.code_digest),
        )
        matching.pair_equal(
            base_key=lambda violation: self.place_in_head(violation=violation),
            head_key=lambda violation: self.place(
                violation=violation, path=violation.path
            ),
        )
        matching.pair_similar(
            similarity=self.similarity, least_similarity=self.least_similarity
        )
        return matching

    @staticmethod
    def place(
        *, violation: PlacedViolation, path: PurePosixPath
    ) -> tuple[DebtRule, PurePosixPath, str]:
        """
        :param path: The file the violation is taken to be in.
        :return: The rule, the file and the definition.
        """
        return violation.rule, path, violation.qualified_name

    def place_in_head(
        self, *, violation: PlacedViolation
    ) -> tuple[DebtRule, PurePosixPath, str]:
        """
        :param violation: A violation of the base.
        :return: Its :meth:`place`, in the file git takes its file for in the head.
        """
        return self.place(
            violation=violation,
            path=self.head_path_by_base_path.get(violation.path, violation.path),
        )

    def similarity(self, base: PlacedViolation, head: PlacedViolation) -> float:
        """
        :return: How alike the definitions holding the two violations are, or for two in
            one file the statements breaking the rule if those are more alike, from 0 to
            1.
        """
        of_definitions = self.base.meaning_around(violation=base).similarity_to(
            self.head.meaning_around(violation=head)
        )
        head_path = self.head_path_by_base_path.get(base.path, base.path)
        if head_path != head.path or not head.path.match(CheckedFile.PYTHON_SOURCE):
            return of_definitions
        of_statements = self.base.statement_of(violation=base).similarity_to(
            self.head.statement_of(violation=head)
        )
        return max(of_definitions, of_statements)

    @cached_property
    def base_definition_digests(self) -> frozenset[str]:
        """
        What each function and class of the base's changed files says, as digests.
        """
        return frozenset(
            definition.own_meaning.digest
            for path in self.base_scan.readable_paths
            if path.match(CheckedFile.PYTHON_SOURCE)
            for definition in self.base.outline(path=path).definitions
        )

    def is_in_touched_definition(self, *, violation: PlacedViolation) -> bool:
        """
        :param violation: A violation of the head.
        :return: Whether it sits in a function or class no file of the base held as is.
        """
        if not violation.qualified_name:
            return False
        around = self.head.outline(path=violation.path).definition_around(
            line=violation.line
        )
        return (
            around is not None
            and around.own_meaning.digest not in self.base_definition_digests
        )


# %% every file of one commit


@dataclass(frozen=True, kw_only=True)
class CommitScan:
    """
    Finds every violation in one commit, not only in the files a change touches.
    """

    git: GitCommandRunner
    """
    The checkout holding the commit.
    """

    commit: str
    """
    The commit.
    """

    checks: RuleChecks
    """
    The rules to look for besides ruff's.
    """

    def violations(self) -> tuple[PlacedViolation, ...]:
        """
        :return: Every violation in every file debt is counted in.
        """
        with CommitSnapshot(git=self.git, commit=self.commit) as directory:
            return DirectoryScan(
                directory=directory,
                paths=DebtComparison.scanned_paths(
                    directory=directory,
                    paths=self.git.paths_at(commit=self.commit),
                    counted_files=CountedFiles(),
                ),
                checks=self.checks.in_directory(directory=directory),
            ).violations()
