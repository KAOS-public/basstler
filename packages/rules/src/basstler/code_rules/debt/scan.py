"""
The violations in the files of one commit, each with the definition it sits in.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import override

import libcst

from basstler.code_modification.positions import PositionedModule
from basstler.code_rules.address_building import HandBuiltAddressChecker
from basstler.code_rules.checker import (
    CheckedFile,
    CodeRuleChecker,
    CodeRuleViolation,
)
from basstler.code_rules.debt.outline import CodeMeaning, SourceOutline
from basstler.code_rules.debt.ruff_rules import RuffReport
from basstler.code_rules.debt.rule import DebtRule, RuleEnforcement
from basstler.code_rules.debt.syntax_rules import (
    GetattrChecker,
    MissingSectionsChecker,
    TryExceptChecker,
    UnfrozenDataclassChecker,
)
from basstler.code_rules.docstring_presence import (
    ImportedModule,
    MissingDocstringChecker,
)
from basstler.code_rules.downstream_requirements import DownstreamRequirementChecker
from basstler.code_rules.package_boundaries import PackageBoundaryChecker
from basstler.code_rules.rules.code_quality import (
    CodeStyleRules,
    ErrorsRules,
    MutabilityRules,
)
from basstler.code_rules.ruleset import ProjectCodeRules
from basstler.package_map import Workspace
from basstler.text_file import TextFile

# %% documented without importing


@dataclass(frozen=True, kw_only=True)
class UnimportedDocstringChecker(MissingDocstringChecker):
    """
    :class:`~basstler.code_rules.docstring_presence.MissingDocstringChecker` for the
    files of another commit, which must not be imported: no class is looked up, so no
    method is reported.
    """

    @override
    def undocumented_definitions(
        self,
        *,
        path: Path,
        module: PositionedModule,
        parent: libcst.CSTNode,
        scope: tuple[str, ...] | None,
        imported: ImportedModule,
        methods: frozenset[libcst.CSTNode] = frozenset(),
    ) -> Iterator[CodeRuleViolation]:
        return super().undocumented_definitions(
            path=path,
            module=module,
            parent=parent,
            scope=None,
            imported=imported,
            methods=methods,
        )


# %% a violation and where it sits


@dataclass(frozen=True, kw_only=True, order=True)
class PlacedViolation:
    """
    One violation with the definition it sits in.
    """

    rule: DebtRule
    """
    The rule broken.
    """

    path: PurePosixPath
    """
    The file, from the repository's root.
    """

    line: int
    """
    The line it is reported on; never used to match it.
    """

    description: str
    """
    What is wrong and how to fix it.
    """

    qualified_name: str
    """
    The innermost definition holding it, empty at module level.
    """

    code_digest: str
    """
    The :attr:`~basstler.code_rules.debt.outline.CodeMeaning.digest` of the statement
    that breaks the rule.
    """

    @property
    def package(self) -> str:
        """
        The part of the repository the file belongs to: ``packages/<part>`` for a
        distribution's, else the top directory; empty for a file at the root.
        """
        depth = 2 if self.path.parts[0] == "packages" else 1
        return PurePosixPath(*self.path.parts[:-1][:depth]).as_posix()

    def render(self) -> str:
        """
        :return: The violation as it is printed.
        """
        place = f" (in {self.qualified_name})" if self.qualified_name else ""
        return f"{self.path.as_posix()}:{self.line}: {self.description}{place}"


# %% the rules with a checker


@dataclass(frozen=True, kw_only=True)
class RuleCheck:
    """
    A counted rule and the checker finding its violations.
    """

    rule: DebtRule
    """
    The rule.
    """

    checker: CodeRuleChecker
    """
    What finds its violations.
    """


@dataclass(frozen=True, kw_only=True)
class RuleChecks:
    """
    Every counted rule a checker of this package finds.
    """

    checks: tuple[RuleCheck, ...]
    """
    The rules with their checkers.
    """

    @classmethod
    def from_project(cls, *, project_root: Path) -> RuleChecks:
        """
        :param project_root: The project whose playbook declares the enforced rules.
        :return: The rules ``basstler code-rules check`` enforces, without the two that
            read the installed package instead of the file, and the rules of
            ``AGENTS.md`` no checker enforces yet.
        """
        enforced = [
            RuleCheck(
                rule=DebtRule.from_checker(
                    rule=rule,
                    checker=rule.checker,
                    enforcement=RuleEnforcement.CHECKER,
                ),
                checker=UnimportedDocstringChecker()
                if isinstance(rule.checker, MissingDocstringChecker)
                else rule.checker,
            )
            for top_section in ProjectCodeRules.from_project(
                project_root=project_root
            ).sections
            for section in top_section.descendants
            for rule in section
            if rule.checker is not None
            and not isinstance(
                rule.checker, PackageBoundaryChecker | HandBuiltAddressChecker
            )
        ]
        read = [
            RuleCheck(
                rule=DebtRule.from_checker(
                    rule=rule, checker=checker, enforcement=RuleEnforcement.READING
                ),
                checker=checker,
            )
            for rule, checker in (
                (ErrorsRules.NEVER_TRY_EXCEPT, TryExceptChecker()),
                (CodeStyleRules.ACCESS_ATTRIBUTES_DIRECTLY, GetattrChecker()),
                (MutabilityRules.FROZEN_BY_DEFAULT, UnfrozenDataclassChecker()),
                (CodeStyleRules.DIVIDE_FILES_INTO_SECTIONS, MissingSectionsChecker()),
            )
        ]
        return cls(checks=(*enforced, *read))

    @property
    def rules(self) -> tuple[DebtRule, ...]:
        """
        The rules alone.
        """
        return tuple(check.rule for check in self.checks)

    def in_directory(self, *, directory: Path) -> RuleChecks:
        """
        :param directory: The files of a commit.
        :return: The same rules, reading the distributions of that directory.
        """
        return RuleChecks(
            checks=tuple(
                replace(
                    check,
                    checker=replace(check.checker, workspace=Workspace(root=directory)),
                )
                if isinstance(check.checker, DownstreamRequirementChecker)
                else check
                for check in self.checks
            )
        )


# %% scanning


@dataclass(frozen=True, kw_only=True)
class DirectoryScan:
    """
    Finds the violations in files of one directory.
    """

    directory: Path
    """
    The directory, holding the files of a commit.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files to scan, from :attr:`directory`.
    """

    checks: RuleChecks
    """
    The rules to look for besides ruff's.
    """

    worker_count: int = 4
    """
    How many processes share the work.
    """

    batch_size: int = 6
    """
    How many files a process takes at a time.
    """

    @cached_property
    def ruff_report(self) -> RuffReport:
        """
        What ruff finds in the Python files.
        """
        sources = [path for path in self.paths if path.match(CheckedFile.PYTHON_SOURCE)]
        if not sources:
            return RuffReport(directory=self.directory, findings=())
        return RuffReport.from_run(directory=self.directory, paths=sources)

    @cached_property
    def readable_paths(self) -> tuple[PurePosixPath, ...]:
        """
        The files that are no invalid Python.
        """
        return tuple(
            path
            for path in self.paths
            if self.directory / path not in self.ruff_report.unparsable_files
        )

    def violations(self) -> tuple[PlacedViolation, ...]:
        """
        :return: Every violation in the files; one that is no valid Python has none.
        """
        found_by_ruff: dict[PurePosixPath, list[tuple[DebtRule, CodeRuleViolation]]] = (
            defaultdict(list)
        )
        for rule, violation in self.ruff_report.violations():
            path = violation.path.relative_to(self.directory).as_posix()
            found_by_ruff[PurePosixPath(path)].append((rule, violation))
        return tuple(
            sorted(
                [
                    *self.checked_in_batches(paths=self.readable_paths),
                    *(
                        placed
                        for path, found in found_by_ruff.items()
                        for placed in self.placed(path=path, found=found)
                    ),
                ]
            )
        )

    def checked_in_batches(
        self, *, paths: Sequence[PurePosixPath]
    ) -> Iterator[PlacedViolation]:
        """
        :return: What :attr:`checks` finds, from as many processes as there is work for.
        """
        batches = [
            paths[start : start + self.batch_size]
            for start in range(0, len(paths), self.batch_size)
        ]
        if min(len(batches), self.worker_count) <= 1:
            yield from self.checked(paths=paths)
            return
        with ProcessPoolExecutor(max_workers=self.worker_count) as executor:
            for batch in executor.map(self.checked_batch, batches):
                yield from batch

    def checked_batch(self, paths: Sequence[PurePosixPath]) -> list[PlacedViolation]:
        """
        :return: What :meth:`checked` finds, as a list a process can send back.
        """
        return list(self.checked(paths=paths))

    def checked(self, *, paths: Sequence[PurePosixPath]) -> Iterator[PlacedViolation]:
        """
        :return: What :attr:`checks` finds in the files.
        """
        for path in paths:
            yield from self.placed(
                path=path,
                found=[
                    (check.rule, violation)
                    for check in self.checks.checks
                    if path.match(check.checker.checked_file)
                    for violation in check.checker.violations(
                        path=self.directory / path
                    )
                ],
            )

    def placed(
        self,
        *,
        path: PurePosixPath,
        found: Sequence[tuple[DebtRule, CodeRuleViolation]],
    ) -> Iterator[PlacedViolation]:
        """
        :param found: The violations of one file, with their rules.
        :return: Them, each with the definition it sits in.
        """
        if not found:
            return
        source = TextFile(path=self.directory / path).read()
        is_python = path.match(CheckedFile.PYTHON_SOURCE)
        outline = SourceOutline(source=source if is_python else "")
        for rule, violation in found:
            around = outline.definition_around(line=violation.first_line)
            meaning = (
                outline.meaning_at(
                    first_line=violation.first_line, last_line=violation.last_line
                )
                if is_python
                else CodeMeaning.from_text(
                    text=source.splitlines()[violation.first_line - 1]
                )
            )
            yield PlacedViolation(
                rule=rule,
                path=path,
                line=violation.first_line,
                description=violation.description,
                qualified_name="" if around is None else around.qualified_name,
                code_digest=meaning.digest,
            )
