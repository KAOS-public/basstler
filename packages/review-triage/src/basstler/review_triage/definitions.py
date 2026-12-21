"""
The functions, methods and classes a commit defines, looked up by name and by the
classes they inherit from.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from basstler.code_catalogue.definitions import (
    AnyDefinition,
    AttributePlace,
    ClassDefinition,
    FunctionDefinition,
)
from basstler.code_catalogue.reader import DefinitionReader

CallableDefinition = FunctionDefinition | ClassDefinition
"""
Anything a call may refer to by name.
"""

# %% one file


@dataclass(frozen=True)
class FileDefinitions:
    """
    The catalogue's records of one file read on its own.
    """

    definitions: tuple[AnyDefinition, ...]
    """
    Every definition of the file, its module first.
    """

    @classmethod
    def from_text(cls, text: str, file: PurePosixPath) -> FileDefinitions:
        """
        :param text: The content of a Python file.
        :param file: Where it is.
        :return: Its definitions.
        :raises SyntaxError: If it is not valid Python.
        """
        return cls(DefinitionReader.for_file_alone(text, file).definitions())

    @property
    def callables(self) -> tuple[CallableDefinition, ...]:
        """
        Its functions, methods and classes, at any depth.
        """
        return tuple(
            one for one in self.definitions if isinstance(one, CallableDefinition)
        )

    @property
    def top_level_members(self) -> tuple[AnyDefinition, ...]:
        """
        The functions, classes and values its module always defines.
        """
        return tuple(
            one
            for one in self.members_of(self.definitions[0])
            if not one.is_conditional
        )

    @property
    def top_level_classes(self) -> tuple[ClassDefinition, ...]:
        """
        The classes among :attr:`top_level_members`.
        """
        return tuple(
            one for one in self.top_level_members if isinstance(one, ClassDefinition)
        )

    @property
    def names_outside_functions(self) -> frozenset[str]:
        """
        The names it defines in its module and in its classes, attributes included.
        """
        classes = {
            one.qualified_name: one
            for one in self.definitions
            if isinstance(one, ClassDefinition)
        }
        return frozenset(
            {
                one.name
                for one in self.definitions
                if one.owner == self.definitions[0].qualified_name
                or one.owner in classes
            }
            | {
                attribute.name
                for one in classes.values()
                for attribute in one.attributes
                if attribute.place is AttributePlace.CLASS_BODY
            }
        )

    def members_of(self, owner: AnyDefinition) -> tuple[AnyDefinition, ...]:
        """
        :param owner: A definition of the file.
        :return: What it holds directly.
        """
        return tuple(
            one for one in self.definitions if one.owner == owner.qualified_name
        )


# %% where definitions are found


class DefinitionSearch(ABC):
    """
    Finds the Python files of one commit by what they hold, and reads them.
    """

    @abstractmethod
    def files_defining(self, names: frozenset[str]) -> tuple[str, ...]:
        """
        :param names: Names of functions, methods or classes.
        :return: A key for every file defining one of them; files defining none may be
            among them.
        """

    @abstractmethod
    def files_mentioning(self, name: str) -> tuple[str, ...]:
        """
        :param name: A name, such as that of a class.
        :return: A key for every file holding it as a whole word; files not holding it
            may be among them.
        """

    @abstractmethod
    def text_of(self, file: str) -> str:
        """
        :param file: The key of a file this search found.
        :return: Its content.
        """


@dataclass(frozen=True)
class SourceDefinitions(DefinitionSearch):
    """
    Searches a fixed set of Python file contents, each keyed by its position.
    """

    texts: tuple[str, ...] = ()
    """
    The contents searched.
    """

    def files_defining(self, names: frozenset[str]) -> tuple[str, ...]:
        return tuple(map(str, range(len(self.texts))))

    def files_mentioning(self, name: str) -> tuple[str, ...]:
        return tuple(map(str, range(len(self.texts))))

    def text_of(self, file: str) -> str:
        return self.texts[int(file)]


# %% the index


@dataclass
class DefinitionIndex:
    """
    The definitions of one commit by name and by the classes they inherit from, each
    file read once and each search made once.
    """

    search: DefinitionSearch = field(default_factory=SourceDefinitions)
    """
    Where the definitions are found.
    """

    by_file: dict[str, tuple[CallableDefinition, ...]] = field(default_factory=dict)
    """
    The definitions of each file read so far, by its key.
    """

    by_name: dict[str, tuple[CallableDefinition, ...]] = field(default_factory=dict)
    """
    Every definition of each name looked up so far.
    """

    direct_subclasses: dict[str, tuple[ClassDefinition, ...]] = field(
        default_factory=dict
    )
    """
    The classes naming each class looked up so far among their bases.
    """

    def file_definitions(self, files: tuple[str, ...]) -> Iterator[CallableDefinition]:
        """
        :param files: Keys of files the search found.
        :return: Every definition they hold, each file read the first time only.
        """
        for file in files:
            if file not in self.by_file:
                self.by_file[file] = FileDefinitions.from_text(
                    self.search.text_of(file), PurePosixPath(file)
                ).callables
            yield from self.by_file[file]

    def load(self, names: frozenset[str]) -> None:
        """
        Find the definitions of every name not looked up yet, in one search.

        :param names: Names of functions, methods or classes.
        """
        missing = names - self.by_name.keys()
        if not missing:
            return
        found: dict[str, list[CallableDefinition]] = {name: [] for name in missing}
        files = self.search.files_defining(frozenset(missing))
        for definition in self.file_definitions(files):
            if definition.name in found:
                found[definition.name].append(definition)
        self.by_name |= {name: tuple(named) for name, named in found.items()}

    def definitions_of(self, name: str) -> tuple[CallableDefinition, ...]:
        """
        :param name: The name of a function, method or class.
        :return: Every definition of it.
        """
        self.load(frozenset({name}))
        return self.by_name[name]

    def classes_named(self, name: str) -> tuple[ClassDefinition, ...]:
        """
        :param name: The name of a class.
        :return: Every class definition of it.
        """
        return tuple(
            definition
            for definition in self.definitions_of(name)
            if isinstance(definition, ClassDefinition)
        )

    def is_identity(self, name: str) -> bool:
        """
        :param name: The name a decorator is referred to by.
        :return: Whether every definition of it is a plain function returning its only
            argument, at least one being found.
        """
        definitions = self.definitions_of(name)
        return bool(definitions) and all(
            isinstance(definition, FunctionDefinition)
            and definition.returns_its_argument
            for definition in definitions
        )

    # %%% the class hierarchy

    def subclasses_of(self, name: str) -> list[ClassDefinition]:
        """
        :param name: The name of a class.
        :return: Every class inheriting from a class of that name, at any depth.
        """
        found: list[ClassDefinition] = []
        visited = {name}
        pending = [name]
        while pending:
            current = pending.pop()
            if current not in self.direct_subclasses:
                files = self.search.files_mentioning(current)
                self.direct_subclasses[current] = tuple(
                    definition
                    for definition in self.file_definitions(files)
                    if isinstance(definition, ClassDefinition)
                    and current in {base.name for base in definition.bases}
                )
            for subclass in self.direct_subclasses[current]:
                found.append(subclass)
                if subclass.name not in visited:
                    visited.add(subclass.name)
                    pending.append(subclass.name)
        return found

    def ancestors_of(self, classes: list[ClassDefinition]) -> list[ClassDefinition]:
        """
        :param classes: Class definitions.
        :return: Every class of the commit they inherit from, at any depth.
        """
        found: list[ClassDefinition] = []
        visited: set[str] = set()
        pending = [
            base.name
            for definition in classes
            for base in definition.bases
            if base.name
        ]
        while pending:
            current = pending.pop()
            if current in visited:
                continue
            visited.add(current)
            for definition in self.classes_named(current):
                found.append(definition)
                pending.extend(base.name for base in definition.bases if base.name)
        return found
