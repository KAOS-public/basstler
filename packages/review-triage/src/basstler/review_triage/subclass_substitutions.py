"""
Finding the classes a pull request may replace by a subclass made only of members moved
down from them, as renames a file may follow.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    ClassDefinition,
    DefinitionKind,
    DefinitionPart,
)
from basstler.git.commit_range import FileVersions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.definitions import FileDefinitions
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    Rename,
    RenameDecisions,
)
from basstler.locations import FileSuffix

# %% one class and its subclass


@dataclass(frozen=True)
class MemberContent:
    """
    All of a class's member that its record and those of its type parameters hold, equal
    for a member moved unchanged.
    """

    name: str
    """
    The member's name.
    """

    parts: Mapping[DefinitionPart, Hashable]
    """
    What each part of it holds.
    """

    type_parameters: tuple[Mapping[DefinitionPart, Hashable], ...]
    """
    What each part of each type parameter it declares holds.
    """


@dataclass(frozen=True)
class ClassInFile:
    """
    A class, with the file whose records hold its members.
    """

    definition: ClassDefinition
    """
    The class.
    """

    file_definitions: FileDefinitions
    """
    Every definition of its file.
    """

    @cached_property
    def members(self) -> tuple[AnyDefinition, ...]:
        """
        The methods and classes its body defines.
        """
        return self.file_definitions.members_of(self.definition)

    @cached_property
    def member_contents(self) -> tuple[MemberContent, ...]:
        """
        What each of :attr:`members` is, in the same order.
        """
        return tuple(
            MemberContent(
                member.name,
                member.parts,
                tuple(
                    held.parts
                    for held in self.file_definitions.members_of(member)
                    if held.kind is DefinitionKind.TYPE_PARAMETER
                ),
            )
            for member in self.members
        )


@dataclass(frozen=True)
class ClassVersions:
    """
    A class the pull request keeps, as its base and head commits define it.
    """

    base: ClassInFile
    """
    The class in the base commit.
    """

    head: ClassInFile
    """
    The class in the head commit.
    """

    @classmethod
    def from_module(cls, change: FileVersions, name: str) -> ClassVersions | None:
        """
        :param change: A module both commits hold.
        :param name: A class's name.
        :return: The class's versions, ``None`` when either commit's module defines
            no top-level class of that name.
        """
        base, head = (
            next(
                (
                    ClassInFile(definition, file_definitions)
                    for definition in file_definitions.top_level_classes
                    if definition.name == name
                ),
                None,
            )
            for file_definitions in (
                FileDefinitions.from_text(text or "", change.path)
                for text in (change.base_text, change.head_text)
            )
        )
        if base is None or head is None:
            return None
        return cls(base, head)

    def is_substituted_by(self, subclass: ClassInFile) -> bool:
        """
        :param subclass: A class the head commit adds, deriving from this one alone.
        :return: Whether it is decorated as this class is, and holds nothing but
            methods this class held unchanged in the base commit and no longer holds.
        """
        decorators, base_decorators = (
            definition.parts[DefinitionPart.DECORATORS]
            for definition in (subclass.definition, self.base.definition)
        )
        if (
            decorators != base_decorators
            or not subclass.definition.holds_only_definitions
        ):
            return False
        head_names = {member.name for member in self.head.members}
        return bool(subclass.members) and all(
            member.kind is DefinitionKind.METHOD
            and member.name not in head_names
            and content in self.base.member_contents
            for member, content in zip(
                subclass.members, subclass.member_contents, strict=True
            )
        )


@dataclass(frozen=True)
class SubclassCandidate:
    """
    A class the head commit adds deriving from one imported class alone.
    """

    subclass: ClassInFile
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


@dataclass(frozen=True)
class SubclassSubstitutionDetection(RenameSource):
    """
    Detects a class the head commit keeps and derives a new subclass from, holding only
    members moved down into it: a file may use the subclass in the class's place.
    """

    @classproperty
    def label(cls) -> str:
        return "subclass substitution"

    def decisions(self, changes: PullRequestChanges) -> RenameDecisions:
        """
        :meth:`RenameSource.decisions`, accepting the class each such subclass may
        replace, as its name and its dotted path.
        """
        candidates = [
            candidate
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and change.head_text is not None
            and PythonSource.every_version_parses(change)
            for candidate in self.candidates_in(change, changes)
        ]
        if not candidates:
            return RenameDecisions()
        kept_modules = {
            CommitModules(changes.commits.base_tree).module_path(
                change.previous_path or change.path
            ): (change)
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and change.base_text is not None
            and change.head_text is not None
        }
        renames = []
        for candidate in candidates:
            module, _, name = candidate.class_path.rpartition(DOTTED_NAME_SEPARATOR)
            change = kept_modules.get(module)
            versions = change and ClassVersions.from_module(change, name)
            if versions is None or not versions.is_substituted_by(candidate.subclass):
                continue
            renames.append(Rename(name, candidate.subclass.definition.name, self))
            renames.append(Rename(candidate.class_path, candidate.subclass_path, self))
        return RenameDecisions(tuple(renames))

    @staticmethod
    def candidates_in(
        change: FileVersions, changes: PullRequestChanges
    ) -> Iterator[SubclassCandidate]:
        """
        :param change: A module the head commit holds.
        :param changes: The pull request.
        :return: Each class the module adds deriving from one imported class alone.
        """
        head = PythonSource(change.head_text or "", change.path.parent.parts)
        base_names = (
            PythonSource(change.base_text).defined_names
            if change.base_text is not None
            else frozenset()
        )
        definitions = FileDefinitions.from_text(head.text, change.path)
        for subclass in definitions.top_level_classes:
            if (
                subclass.name in base_names
                or subclass.keywords
                or len(subclass.bases) != 1
            ):
                continue
            sources = head.import_bindings.sources_of(subclass.bases[0].text)
            if len(sources) != 1:
                continue
            yield SubclassCandidate(
                ClassInFile(subclass, definitions),
                next(iter(sources)),
                f"{CommitModules(changes.commits.head_tree).module_path(change.path)}"
                f"{DOTTED_NAME_SEPARATOR}{subclass.name}",
            )
