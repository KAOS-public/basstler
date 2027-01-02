"""
Telling which top-level definition a pull request adds carries on one it removes, by how
alike their code is.
"""

from __future__ import annotations

import ast
import difflib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import TypeVar

from basstler.git.base_and_head import BaseAndHead
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.locations import FileSuffix
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.renames import ModuleMember

Candidate = TypeVar("Candidate")
"""
What is compared with one definition.
"""

# %% one definition's code


@dataclass(frozen=True, kw_only=True)
class DefinitionCode:
    """
    The code of one top-level definition, formatting and comments left out.
    """

    statement_type: type[ast.stmt]
    """
    The type of the statement defining it, a plain function's for an ``async`` one.
    """

    code_lines: tuple[str, ...]
    """
    The statement as Python unparses it, line by line.
    """

    @classmethod
    def from_statement(cls, *, statement: ast.stmt) -> DefinitionCode:
        """
        :param statement: A top-level statement defining one name.
        :return: Its code.
        """
        statement_type = type(statement)
        if isinstance(statement, ast.AsyncFunctionDef):
            statement_type = ast.FunctionDef
        return cls(
            statement_type=statement_type,
            code_lines=tuple(ast.unparse(statement).splitlines()),
        )

    def measure_likeness(self, *, other: DefinitionCode) -> float:
        """
        :param other: Another definition's code.
        :return: The share of their lines the two have in common, in order, from 0 to
            1; 0 when their statements are of different types.
        """
        if self.statement_type is not other.statement_type:
            return 0.0
        return difflib.SequenceMatcher(
            a=self.code_lines, b=other.code_lines, autojunk=False
        ).ratio()


# %% the definitions of one commit


@dataclass(frozen=True, kw_only=True)
class CommitDefinitions:
    """
    The top-level definitions one commit makes in the modules a pull request changes.
    """

    code_by_definition: Mapping[ModuleMember, DefinitionCode]
    """
    The code of each definition that only one statement of one module makes.
    """

    @classmethod
    def from_modules(
        cls, *, modules: Iterable[tuple[str, PythonSource]]
    ) -> CommitDefinitions:
        """
        :param modules: The dotted path of each module with its version in the commit.
        :return: The definitions those versions make.
        """
        statements: dict[ModuleMember, list[ast.stmt]] = {}
        for module, source in modules:
            for statement in source.tree.body:
                for name in PythonSource.names_defined_by(statement=statement):
                    definition = ModuleMember(module=module, member_name=name)
                    statements.setdefault(definition, []).append(statement)
        return cls(
            code_by_definition={
                definition: DefinitionCode.from_statement(statement=defining[0])
                for definition, defining in statements.items()
                if len(defining) == 1
            }
        )

    def definitions_missing_from(
        self, *, other_commit: CommitDefinitions
    ) -> list[ModuleMember]:
        """
        :param other_commit: The definitions another commit makes.
        :return: Those only this commit makes, by their dotted path.
        """
        return sorted(
            self.code_by_definition.keys() - other_commit.code_by_definition.keys(),
            key=lambda definition: definition.dotted_path,
        )


# %% which added definition carries on a removed one


@dataclass(frozen=True, kw_only=True)
class DefinitionSuccession:
    """
    Pairs each top-level definition a pull request removes with the one it adds that is
    most like it, where each of the two is the other's single closest match.
    """

    base_commit_definitions: CommitDefinitions
    """
    The definitions of the changed modules in the base commit.
    """

    head_commit_definitions: CommitDefinitions
    """
    The definitions of the changed modules in the head commit.
    """

    @classmethod
    def from_changes(cls, *, changes: PullRequestChanges) -> DefinitionSuccession:
        """
        :param changes: A pull request and the files it changes.
        :return: The succession of the definitions of its Python modules.
        """
        modules = [
            change
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and PythonSource.every_version_parses(change=change)
        ]
        base_modules = CommitModules(tree=changes.commits.base_tree)
        head_modules = CommitModules(tree=changes.commits.head_tree)
        return cls(
            base_commit_definitions=CommitDefinitions.from_modules(
                modules=(
                    (
                        base_modules.module_path(
                            path=change.previous_path or change.path
                        ),
                        PythonSource.from_text(text=change.base_text),
                    )
                    for change in modules
                    if change.base_text is not None
                )
            ),
            head_commit_definitions=CommitDefinitions.from_modules(
                modules=(
                    (
                        head_modules.module_path(path=change.path),
                        PythonSource.from_text(text=change.head_text),
                    )
                    for change in modules
                    if change.head_text is not None
                )
            ),
        )

    @cached_property
    def successors(self) -> Mapping[ModuleMember, ModuleMember]:
        """
        The added definition carrying on each removed one that has one.
        """
        base, head = self.base_commit_definitions, self.head_commit_definitions
        removed = base.definitions_missing_from(other_commit=head)
        added = head.definitions_missing_from(other_commit=base)
        likeness = {
            (old, new): base.code_by_definition[old].measure_likeness(
                other=head.code_by_definition[new]
            )
            for old in removed
            for new in added
        }
        closest_removed = {
            new: self.find_single_closest(
                likeness_by_candidate={old: likeness[old, new] for old in removed}
            )
            for new in added
        }
        closest_added = {
            old: self.find_single_closest(
                likeness_by_candidate={new: likeness[old, new] for new in added}
            )
            for old in removed
        }
        return {
            old: new
            for old, new in closest_added.items()
            if new is not None and closest_removed[new] == old
        }

    @cached_property
    def predecessors(self) -> Mapping[ModuleMember, ModuleMember]:
        """
        The removed definition each added one carries on.
        """
        return {added: removed for removed, added in self.successors.items()}

    def is_uncontested(self, *, removed: ModuleMember, added: ModuleMember) -> bool:
        """
        :param removed: A definition the pull request removes.
        :param added: One it adds.
        :return: Whether neither is paired with another definition.
        """
        return (
            self.successors.get(removed, added) == added
            and self.predecessors.get(added, removed) == removed
        )

    @staticmethod
    def find_single_closest(
        *, likeness_by_candidate: Mapping[Candidate, float]
    ) -> Candidate | None:
        """
        :param likeness_by_candidate: How alike each candidate is to one definition.
        :return: The candidate more alike than every other, ``None`` when none is or
            nothing of the closest is alike.
        """
        greatest = max(likeness_by_candidate.values(), default=0.0)
        closest = [
            candidate
            for candidate, likeness in likeness_by_candidate.items()
            if likeness == greatest
        ]
        return closest[0] if greatest > 0 and len(closest) == 1 else None
