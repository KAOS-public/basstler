"""
Finding the classes a pull request may replace by a subclass made only of members moved
down from them, as renames a file may follow.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass

from basstler.git.base_and_head import BaseAndHead
from basstler.class_property import classproperty
from basstler.git.commit_range import FileVersions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.old_and_new import OldAndNew
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    Rename,
    RenameDecisions,
)
from basstler.locations import FileSuffix

# %% one class and its subclass


@dataclass(frozen=True, kw_only=True)
class ClassVersions:
    """
    A class the pull request keeps, as its base and head commits define it.
    """

    module: str
    """
    The dotted path of the module defining it in the base commit.
    """

    definitions: BaseAndHead[ast.ClassDef]
    """
    The class in each commit.
    """

    @classmethod
    def from_module(
        cls, *, change: FileVersions, module: str, name: str
    ) -> ClassVersions | None:
        """
        :param change: A module both commits hold.
        :param module: Its dotted path in the base commit.
        :param name: A class's name.
        :return: The class's versions, ``None`` when either commit's module defines
            no top-level class of that name.
        """
        definitions = change.texts.apply_to_each(
            function=lambda text: next(
                (
                    statement
                    for statement in PythonSource.from_text(text=text or "").tree.body
                    if isinstance(statement, ast.ClassDef) and statement.name == name
                ),
                None,
            )
        )
        if None in definitions:
            return None
        return cls(module=module, definitions=definitions)

    def is_substituted_by(self, *, subclass: ast.ClassDef) -> bool:
        """
        :param subclass: A class the head commit adds, deriving from this one alone.
        :return: Whether it is decorated as this class is, and holds nothing but
            members this class held unchanged in the base commit and no longer holds.
        """
        if ast.dump(ast.Module(subclass.decorator_list, [])) != ast.dump(
            ast.Module(self.definitions.base.decorator_list, [])
        ):
            return False
        base_members = {ast.dump(member) for member in self.definitions.base.body}
        head_names = {
            member.name
            for member in self.definitions.head.body
            if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        members = [
            member
            for member in subclass.body
            if not PythonSource.is_documentation(statement=member)
        ]
        return bool(members) and all(
            isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef)
            and member.name not in head_names
            and ast.dump(member) in base_members
            for member in members
        )


@dataclass(frozen=True, kw_only=True)
class SubclassCandidate:
    """
    A class the head commit adds deriving from one imported class alone.
    """

    subclass: ast.ClassDef
    """
    The added class.
    """

    class_path: str
    """
    The dotted path its base class is imported by.
    """

    subclass_path: str
    """
    The dotted path the added class is imported by.
    """


# %% detection


@dataclass(frozen=True, kw_only=True)
class SubclassSubstitutionDetection(RenameSource):
    """
    Detects a class the head commit keeps and derives a new subclass from, holding only
    members moved down into it: a file may use the subclass in the class's place.
    """

    @classproperty
    def label(cls) -> str:
        return "subclass substitution"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        """
        :meth:`RenameSource.decisions`, accepting the class each such subclass may
        replace, as its name and its dotted path.
        """
        candidates = [
            candidate
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and change.texts.head is not None
            and PythonSource.every_version_parses(change=change)
            for candidate in self.candidates_in(change=change, changes=changes)
        ]
        if not candidates:
            return RenameDecisions()
        kept_modules = {
            CommitModules(tree=changes.commits.trees.base).module_path(
                path=change.paths.old
            ): (change)
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and change.texts.base is not None
            and change.texts.head is not None
            and PythonSource.every_version_parses(change=change)
        }
        renames = []
        for candidate in candidates:
            module, _, name = candidate.class_path.rpartition(DOTTED_NAME_SEPARATOR)
            change = kept_modules.get(module)
            versions = change and ClassVersions.from_module(
                change=change, module=module, name=name
            )
            if versions is None or not versions.is_substituted_by(
                subclass=candidate.subclass
            ):
                continue
            renames.append(
                Rename(
                    identifiers=OldAndNew(old=name, new=candidate.subclass.name),
                    found_by=self,
                )
            )
            renames.append(
                Rename(
                    identifiers=OldAndNew(
                        old=candidate.class_path, new=candidate.subclass_path
                    ),
                    found_by=self,
                )
            )
        return RenameDecisions(accepted=tuple(renames))

    @staticmethod
    def candidates_in(
        *, change: FileVersions, changes: PullRequestChanges
    ) -> Iterator[SubclassCandidate]:
        """
        :param change: A module the head commit holds.
        :param changes: The pull request.
        :return: Each class the module adds deriving from one imported class alone.
        """
        head = PythonSource.from_text(
            text=change.texts.head or "",
            package=CommitModules(tree=changes.commits.trees.head).package(
                path=change.path
            ),
        )
        base_names = (
            PythonSource.from_text(text=change.texts.base).defined_names
            if change.texts.base is not None
            else frozenset()
        )
        for subclass in head.tree.body:
            if (
                not isinstance(subclass, ast.ClassDef)
                or subclass.name in base_names
                or subclass.keywords
                or len(subclass.bases) != 1
                or not isinstance(subclass.bases[0], ast.Name)
            ):
                continue
            sources = head.name_bindings_as_written.sources_of(
                bound_name=subclass.bases[0].id
            )
            if len(sources) != 1:
                continue
            yield SubclassCandidate(
                subclass=subclass,
                class_path=next(iter(sources)),
                subclass_path=f"{CommitModules(tree=changes.commits.trees.head).module_path(path=change.path)}"
                f"{DOTTED_NAME_SEPARATOR}{subclass.name}",
            )
