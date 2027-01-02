"""
Proving a Python file's change mechanical by recomputing the fixes of the code rules on
its base version.
"""

from __future__ import annotations

import ast
from collections.abc import Collection
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_rules import rules
from basstler.code_rules.fixes import SourceFixer
from basstler.code_rules.rule import Section
from basstler.code_rules.rule_module import RuleModule
from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import (
    ChangeKind,
    ChangeKinds,
    JudgmentContext,
)
from basstler.review_triage.definition_moves import DefinitionMoveComparison
from basstler.review_triage.python_source import PythonSource

# %% what a rule's fix changes


@dataclass(frozen=True, kw_only=True)
class RuleFixChange(ChangeKind):
    """
    The change the fix of a code rule makes.
    """

    rule: Section
    """
    The rule fixed.
    """

    @classmethod
    def from_rule(cls, *, rule: Section) -> RuleFixChange:
        """
        :param rule: A rule whose checker has a fix.
        :return: The change its fix makes, described by the words of the rule's name.
        """
        return cls(description=rule.name.lower().replace("_", " "), rule=rule)


# %% a version of a file


@dataclass(frozen=True, kw_only=True)
class CommittedSourceFile(EditablePythonSourceFile):
    """
    A Python source file as a commit holds it, whatever the disk holds at its path.
    """

    text: str
    """
    The file's content in the commit.
    """

    def read(self) -> str:
        """
        :return: :attr:`text`.
        """
        return self.text

    def syntax_tree(self) -> ast.Module:
        """
        :meth:`PythonSourceFile.syntax_tree`, of :attr:`text`.
        """
        return ast.parse(self.text, filename=self.path.as_posix())


# %% the judgment


@dataclass(frozen=True, kw_only=True)
class RuleFixComparison(DefinitionMoveComparison):
    """
    Judges a Python file as :class:`DefinitionMoveComparison` does, and one that leaves
    in need of review again with the fixes of the rules only its base version breaks
    recomputed on that version.
    """

    fixable_rules: tuple[Section, ...] = RuleModule(module=rules).fixable_rules
    """
    The rules whose fixes are recomputed.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        """
        :attr:`DefinitionMoveComparison.kinds`, and the fix of each code rule.
        """
        return DefinitionMoveComparison.kinds | {
            RuleFixChange.from_rule(rule=rule)
            for rule in RuleModule(module=rules).fixable_rules
        }

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        """
        :meth:`DefinitionMoveComparison.changes`, compared again with the rules' fixes
        made in the base version when that finds the change in need of review.
        """
        kinds = super().changes(change=change, context=context)
        if (
            kinds is not None
            or change.texts.base is None
            or not PythonSource.every_version_parses(change=change)
        ):
            return kinds
        base = self.source_file(path=change.path, text=change.texts.base)
        head = self.source_file(path=change.path, text=change.texts.head)
        broken_rules = self.broken_rules(
            source_file=base, candidates=self.fixable_rules
        )
        fixed_rules = broken_rules - self.broken_rules(
            source_file=head, candidates=broken_rules
        )
        if not fixed_rules:
            return None
        fix = SourceFixer(
            checkers=tuple(
                rule.checker for rule in self.fixable_rules if rule in fixed_rules
            ),
            leaves_inapplicable_fixes=False,
        ).attempt_module(source_file=base)
        if fix.unsettled_lines:
            return None
        fixed_kinds = super().changes(
            change=replace(
                change, texts=replace(change.texts, base=fix.applied.result.code)
            ),
            context=replace(context, review_reasons=[]),
        )
        if fixed_kinds is None:
            return None
        return fixed_kinds | {
            RuleFixChange.from_rule(rule=rule) for rule in fixed_rules
        }

    @staticmethod
    def source_file(*, path: PurePosixPath, text: str) -> CommittedSourceFile:
        """
        :param path: Where a commit holds the file.
        :param text: Its content there.
        :return: The file as the rules' checkers read it.
        """
        return CommittedSourceFile(path=Path(path), text=text)

    @staticmethod
    def broken_rules(
        *, source_file: CommittedSourceFile, candidates: Collection[Section]
    ) -> frozenset[Section]:
        """
        :param source_file: One version of a changed file.
        :param candidates: Rules whose checker has a fix.
        :return: Those of *candidates* that it breaks in a place their fix removes.
        """
        suspected = [
            rule
            for rule in candidates
            if rule.checker.checks(path=source_file.path)
            and rule.checker.may_be_broken_in(source_file=source_file)
        ]
        if not suspected:
            return frozenset()
        module = PositionedModule(module=source_file.parse())
        return frozenset(
            rule
            for rule in suspected
            if any(True for _ in rule.checker.specifications_of_module(module=module))
        )
