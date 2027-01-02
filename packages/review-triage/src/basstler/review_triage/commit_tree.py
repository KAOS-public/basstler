"""
The Python modules of one commit, searched for their dotted paths and definitions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.base_and_head import BaseAndHead
from basstler.git_subcommand import GitSubcommand
from basstler.regular_expression import (
    CharacterRange,
    CharacterSet,
    RegularExpression,
)
from basstler.git.commands import GitCommandResult, GitOutputMarker
from basstler.locations import (
    FileSuffix,
    PythonProjectDeclaration,
    PythonProjectLocation,
)
from basstler.git.commit_tree import CommitTree, GitGrepExitCode
from basstler.review_triage.definitions import DefinitionSearch
from basstler.review_triage.renames import DOTTED_NAME_SEPARATOR
from basstler.git_option import GitOption

# %% the search


class PythonFilePattern(StrEnum):
    """
    The path patterns of the Python files a definition is searched in.
    """

    MODULE = f"*{FileSuffix.PYTHON}"
    """
    A module's source.
    """

    STUB = f"*{FileSuffix.PYTHON_STUB}"
    """
    A stub declaring a module's types.
    """


class PythonFileName(StrEnum):
    """
    The names Python gives files of a special role.
    """

    PACKAGE_INITIALIZER = f"__init__{FileSuffix.PYTHON}"
    """
    The file that makes a directory a package, its own module the package's.
    """


class DefinitionLinePattern(StrEnum):
    """
    The POSIX extended regular expressions ``git grep`` finds definition lines with.
    """

    DEFINITION = r"^[[:space:]]*(async[[:space:]]+)?(def|class)[[:space:]]+[A-Za-z_][A-Za-z0-9_]*"
    """
    Matches the start of a line defining a function, method or class, up to its name.
    """

    CLASS_HEADER_WITH_BASES = (
        r"^[[:space:]]*class[[:space:]]+[A-Za-z_][A-Za-z0-9_]*[[:space:]]*[(\\]"
    )
    """
    Matches the start of a line defining a class that has bases or continues on the next
    line.
    """


# %% class headers


class BaseListToken(StrEnum):
    """
    The characters that delimit the bases on a line defining a class.
    """

    OPENING = "("
    """
    Starts the bases, or a call or group within them.
    """

    CLOSING = ")"
    """
    Ends what an opening parenthesis started.
    """

    COMMENT = "#"
    """
    Starts a comment, after which the line says nothing of the bases.
    """


@dataclass(frozen=True, kw_only=True)
class ClassHeader:
    """
    A line of a commit that starts defining a class with bases.
    """

    file: str
    """
    The key of the file holding it.
    """

    line: str
    """
    The line's text.
    """

    @cached_property
    def bases(self) -> str | None:
        """
        The text between the parentheses around the class's bases, ``None`` unless
        they close on this line before any comment.
        """
        start = self.line.find(BaseListToken.OPENING)
        if start < 0:
            return None
        depth = 0
        for position, character in enumerate(self.line[start:], start):
            if character == BaseListToken.COMMENT:
                return None
            if character == BaseListToken.OPENING:
                depth += 1
            elif character == BaseListToken.CLOSING:
                depth -= 1
            if depth == 0:
                return self.line[start + 1 : position]
        return None

    @cached_property
    def base_names(self) -> tuple[str, ...]:
        """
        Every Python name among :attr:`bases`, in the order they are written.
        """
        return tuple(self.identifier_pattern().findall(self.bases or ""))

    @classmethod
    def identifier_pattern(cls) -> re.Pattern[str]:
        """
        >>> ClassHeader.identifier_pattern().findall("Base, mixin.Part[int]")
        ['Base', 'mixin', 'Part', 'int']

        :return: Matches a Python name.
        """
        return RegularExpression.sequence(
            CharacterSet.any_of(CharacterRange.ASCII_LETTER, "_"),
            CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "_").zero_or_more(),
        ).compiled()


# %% the commit


@dataclass(frozen=True, kw_only=True)
class CommitModules(DefinitionSearch):
    """
    The Python modules of one commit.
    """

    tree: CommitTree
    """
    The commit's files.
    """

    @classmethod
    def from_trees(
        cls, *, trees: BaseAndHead[CommitTree]
    ) -> BaseAndHead[CommitModules]:
        """
        :param trees: The files of two commits.
        :return: The modules of each.
        """
        return trees.apply_to_each(function=lambda tree: cls(tree=tree))

    def module_path(self, *, path: PurePosixPath) -> str:
        """
        :param path: A module's file.
        :return: The dotted path the module is imported by: from the sources directory
            of the innermost project of the ``src`` layout holding it, namespace
            packages included, else through every enclosing directory that is a
            package.
        """
        components = (
            [] if path.name == PythonFileName.PACKAGE_INITIALIZER else [path.stem]
        )
        sources = self.sources_directory(path=path)
        if sources is not None:
            packages = path.parent.relative_to(sources).parts
            return DOTTED_NAME_SEPARATOR.join((*packages, *components))
        package = path.parent
        while package != PurePosixPath(".") and self.tree.holds(
            path=package / PythonFileName.PACKAGE_INITIALIZER
        ):
            components.insert(0, package.name)
            package = package.parent
        return DOTTED_NAME_SEPARATOR.join(components)

    def sources_directory(self, *, path: PurePosixPath) -> PurePosixPath | None:
        """
        :param path: A file of the commit.
        :return: The innermost directory above it that is the sources directory of a
            project of the ``src`` layout, ``None`` when there is none.
        """
        for directory in path.parents:
            if directory.name == PythonProjectLocation.SOURCES.name and any(
                self.tree.holds(path=directory.parent / declaration)
                for declaration in PythonProjectDeclaration
            ):
                return directory
        return None

    @cached_property
    def import_roots(self) -> tuple[PurePosixPath, ...]:
        """
        The directories the commit's modules are imported from, as :meth:`module_path`
        resolves them: its root, the sources directory of every project of the ``src``
        layout, and every other directory holding a package no package encloses.
        """
        modules = [
            path for path in self.tree.file_paths if path.suffix == FileSuffix.PYTHON
        ]
        sources = {self.sources_directory(path=path) for path in modules} - {None}
        packages = {
            path.parent
            for path in modules
            if path.name == PythonFileName.PACKAGE_INITIALIZER
            and self.sources_directory(path=path) is None
        }
        top_packages = {
            package.parent
            for package in packages
            if packages.isdisjoint(package.parents)
        }
        return tuple(sorted({PurePosixPath("."), *top_packages, *sources}))

    @cached_property
    def unambiguous_python_files(self) -> tuple[PurePosixPath, ...]:
        """
        Every Python file and stub of the commit, those left out whose dotted path
        several modules are imported by, since an import does not say which it means.
        """
        ambiguous = {
            self.path_of(file=file)
            for files in self.module_files.values()
            if len(files) > 1
            for file in files
        }
        return tuple(
            path
            for path in sorted(self.tree.file_paths - ambiguous)
            if any(path.match(pattern) for pattern in PythonFilePattern)
        )

    def package(self, *, path: PurePosixPath) -> tuple[str, ...]:
        """
        :param path: A module's file.
        :return: The dotted path's components of the package the module's relative
            imports start from, empty when the file is in no package.
        """
        module = self.module_path(path=path)
        components = tuple(module.split(DOTTED_NAME_SEPARATOR)) if module else ()
        if path.name == PythonFileName.PACKAGE_INITIALIZER:
            return components
        return components[:-1]

    @cached_property
    def module_files(self) -> dict[str, tuple[str, ...]]:
        """
        A key for every ``.py`` file of the commit importable by each dotted path; more
        than one when the path is ambiguous.
        """
        files: dict[str, list[str]] = {}
        for path in sorted(self.tree.file_paths):
            if path.suffix == FileSuffix.PYTHON:
                files.setdefault(self.module_path(path=path), []).append(
                    f"{self.tree.commit}:{path}"
                )
        return {module: tuple(keys) for module, keys in files.items()}

    @cached_property
    def definition_files(self) -> dict[str, tuple[str, ...]]:
        """
        The files defining a function, method or class of each name, listed by one
        search of the whole commit.

        :raises GitCommandFailed: If the search itself fails.
        """
        search = self.tree.git.attempt(
            GitSubcommand.GREP,
            GitOption.ONLY_MATCHING,
            GitOption.EXTENDED_REGULAR_EXPRESSION,
            GitOption.PATTERN,
            DefinitionLinePattern.DEFINITION,
            str(self.tree.commit),
            GitOption.END_OF_OPTIONS,
            *PythonFilePattern,
        )
        files: dict[str, dict[str, None]] = {}
        for line in self.listed_lines(search=search):
            file, definition = line.rsplit(":", 1)
            files.setdefault(definition.split()[-1], {})[file] = None
        return {name: tuple(listed) for name, listed in files.items()}

    def files_defining(self, *, names: frozenset[str]) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                file for name in names for file in self.definition_files.get(name, ())
            )
        )

    @cached_property
    def class_headers(self) -> tuple[ClassHeader, ...]:
        """
        Every line of the commit starting a class with bases, listed by one search.

        :raises GitCommandFailed: If the search itself fails.
        """
        search = self.tree.git.attempt(
            GitSubcommand.GREP,
            GitOption.NUL_AFTER_FILE_NAME,
            GitOption.EXTENDED_REGULAR_EXPRESSION,
            GitOption.PATTERN,
            DefinitionLinePattern.CLASS_HEADER_WITH_BASES,
            str(self.tree.commit),
            GitOption.END_OF_OPTIONS,
            *PythonFilePattern,
        )
        return tuple(
            ClassHeader(file=file, line=text)
            for file, text in (
                line.split(GitOutputMarker.PATH_TERMINATOR, 1)
                for line in self.listed_lines(search=search)
            )
        )

    @cached_property
    def files_by_base(self) -> dict[str, tuple[str, ...]]:
        """
        The files naming each word among the bases a class header lists on its line.
        """
        files: dict[str, dict[str, None]] = {}
        for header in self.class_headers:
            for word in header.base_names:
                files.setdefault(word, {})[header.file] = None
        return {word: tuple(listed) for word, listed in files.items()}

    @cached_property
    def files_with_unlisted_bases(self) -> tuple[str, ...]:
        """
        The files with a class header whose bases its line does not list in full.
        """
        return tuple(
            dict.fromkeys(
                header.file for header in self.class_headers if header.bases is None
            )
        )

    def files_subclassing(self, *, name: str) -> tuple[str, ...]:
        """
        :param name: A class's name.
        :return: Every file defining a class that may derive from it; files defining
            none may be among them.
        """
        return tuple(
            dict.fromkeys(
                (*self.files_by_base.get(name, ()), *self.files_with_unlisted_bases)
            )
        )

    def files_naming(self, *, word: str) -> tuple[str, ...]:
        """
        :param word: A Python name.
        :return: The key of every Python file of the commit holding it as a whole word.
        :raises GitCommandFailed: If the search itself fails.
        """
        search = self.tree.git.attempt(
            GitSubcommand.GREP,
            GitOption.FILE_NAMES_ONLY,
            GitOption.WHOLE_WORDS,
            GitOption.FIXED_STRINGS,
            GitOption.PATTERN,
            word,
            str(self.tree.commit),
            GitOption.END_OF_OPTIONS,
            *PythonFilePattern,
        )
        return self.listed_lines(search=search)

    @staticmethod
    def path_of(*, file: str) -> PurePosixPath:
        """
        :param file: The key of a file.
        :return: The file's path from the commit's root.
        """
        return PurePosixPath(file.partition(":")[2])

    def texts_of(self, *, files: tuple[str, ...]) -> dict[str, str]:
        return self.tree.git.object_texts(names=files)

    @staticmethod
    def listed_lines(*, search: GitCommandResult) -> tuple[str, ...]:
        """
        :param search: A finished ``git grep``.
        :return: The lines it printed, none when nothing matched.
        :raises GitCommandFailed: If the search itself failed.
        """
        if search.exit_status == GitGrepExitCode.NO_MATCH:
            return ()
        return tuple(search.raise_if_failed().output.splitlines())
