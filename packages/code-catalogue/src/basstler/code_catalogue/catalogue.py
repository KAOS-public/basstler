"""
Every definition of one commit, read from its files without importing any of them.
"""

from __future__ import annotations

import codecs
import gc
import tokenize
from collections.abc import Mapping
from contextlib import ContextDecorator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from io import BytesIO
from pathlib import PurePosixPath

from basstler.code_catalogue.definitions import AnyDefinition, DefinitionRecord
from basstler.code_catalogue.module_paths import ImportRoots
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.resolution import (
    CommitImportResolver,
    ImportResolver,
    ModuleScopes,
    RecordingImportResolver,
    Resolution,
)
from basstler.code_catalogue.scopes import ImportPath
from basstler.code_catalogue.source_module import SourceModule
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_tree import CommitTree
from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix, WorkspaceLocation
from basstler.text_file import UTF_8

BYTE_ORDER_MARK_SUFFIX = "-sig"
"""
Ends the name Python gives the encoding of a file starting with a byte order mark.
"""

# %% files left out


class UnreadableFileReason(StrEnum):
    """
    Why a file's definitions are not in the catalogue.
    """

    NOT_UTF_8 = "not UTF-8"
    """
    Its bytes are not UTF-8 text, or it declares another encoding.
    """

    NOT_PYTHON = "not valid Python"
    """
    Its text does not parse.
    """

    TOO_DEEPLY_NESTED = "too deeply nested"
    """
    Python gives up parsing its text, which may be valid.
    """

    SYMBOLIC_LINK = "symbolic link"
    """
    It is a symbolic link, whose target is not followed.
    """


class UnreadableFile(ValidatedJSONModel):
    """
    A Python file of the commit whose definitions are unknown.
    """

    file: PurePosixPath
    """
    The file, from the commit's root.
    """

    reason: UnreadableFileReason
    """
    Why it could not be read.
    """


# %% the catalogue


@dataclass(frozen=True)
class CommitCatalogue:
    """
    The definitions of one commit.
    """

    commit: str
    """
    The commit's full hash.
    """

    definitions: tuple[DefinitionRecord, ...]
    """
    Every definition of its Python files, ordered by file, then as written, a file's
    module first.
    """

    unreadable_files: tuple[UnreadableFile, ...] = ()
    """
    The Python files whose definitions are missing, ordered by path.
    """

    unreadable_project_files: tuple[PurePosixPath, ...] = ()
    """
    The ``pyproject.toml`` files that cannot be read, so whose import roots are missing,
    ordered by path.
    """


# %% reading a file


class PausedGarbageCollection(ContextDecorator):
    """
    Keeps Python from searching for reference cycles, of which syntax trees and records
    hold none, while a commit's worth of them is built.
    """

    def __enter__(self) -> None:
        """
        Pause the search, unless it is paused already.
        """
        self.was_enabled = gc.isenabled()
        gc.disable()

    def __exit__(self, *failure: object) -> None:
        """
        Go on as before, whether or not the work failed.

        :param failure: What the work raised, which is not handled.
        """
        if self.was_enabled:
            gc.enable()


@dataclass(frozen=True)
class FileReading:
    """
    The definitions of one file, with what they rest on in the rest of its commit.
    """

    module: SourceModule
    """
    The file.
    """

    definitions: tuple[AnyDefinition, ...]
    """
    Its definitions.
    """

    answers: Mapping[ImportPath, Resolution]
    """
    What each path it imports by refers to.
    """

    wildcard_answers: Mapping[str, bool]
    """
    Whether an ``import *`` in it may bind each name read above one.
    """

    @classmethod
    def from_module(cls, module: SourceModule, resolver: ImportResolver) -> FileReading:
        """
        :param module: A file.
        :param resolver: What follows its imports.
        :return: Its reading.
        """
        recording = RecordingImportResolver(resolver)
        definitions = DefinitionReader(module, recording).definitions()
        return cls(module, definitions, recording.answers, recording.wildcard_answers)

    def holds_under(self, resolver: ImportResolver) -> bool:
        """
        :param resolver: What follows the imports of another commit.
        :return: Whether reading the file there gives the same definitions, since all it
            asks of its commit is answered the same.
        """
        return all(
            resolver.imported(path, self.module.file) == answer
            for path, answer in self.answers.items()
        ) and all(
            resolver.may_be_bound_by_wildcard(name, self.module.scopes) == answer
            for name, answer in self.wildcard_answers.items()
        )


# %% reading a commit


@dataclass(frozen=True)
class CommitCatalogueReader:
    """
    Reads the catalogue of one commit.
    """

    tree: CommitTree
    """
    The commit's files.
    """

    other: CommitCatalogueReader | None = None
    """
    The reader of another commit, whose readings are reused for the files both hold the
    same; ``None`` to read every file.
    """

    @classmethod
    def at_revision(
        cls,
        git: GitCommandRunner,
        revision: str,
        other: CommitCatalogueReader | None = None,
    ) -> CommitCatalogueReader:
        """
        :param git: The checkout holding the commit.
        :param revision: The commit, by any name git resolves.
        :param other: As :attr:`other`.
        :return: The reader of its catalogue.
        :raises GitCommandFailed: If the name resolves to no commit.
        """
        return cls(CommitTree(git, git.commit_at(f"{revision}^{{commit}}")), other)

    @PausedGarbageCollection()
    def catalogue(self) -> CommitCatalogue:
        """
        :return: The commit's catalogue.
        :raises GitCommandFailed: If the commit's files cannot be read.
        """
        return CommitCatalogue(
            self.tree.commit,
            tuple(
                definition
                for reading in self.readings.values()
                for definition in reading.definitions
            ),
            self.unreadable_files,
            self.import_roots.unreadable_project_files,
        )

    @cached_property
    def contents(self) -> Mapping[PurePosixPath, bytes]:
        """
        The content of every Python file and project file of the commit, by path.
        """
        return self.tree.contents(
            tuple(
                path
                for path in sorted(self.tree.file_paths)
                if path.suffix == FileSuffix.PYTHON
                or path.name == WorkspaceLocation.METADATA.name
            )
        )

    @cached_property
    def sources(self) -> Mapping[PurePosixPath, ParsedSource]:
        """
        Every Python file that is UTF-8 text and no symbolic link, parsed when first
        asked for.
        """
        return {
            path: self.sources_by_content[content]
            for path, content in self.contents.items()
            if path.suffix == FileSuffix.PYTHON
            and path not in self.tree.symbolic_links
            and content in self.sources_by_content
        }

    @cached_property
    def sources_by_content(self) -> Mapping[bytes, ParsedSource]:
        """
        The one source of each content that is UTF-8 text, those of :attr:`other`
        included, so files of one content are parsed once.
        """
        known = {} if self.other is None else dict(self.other.sources_by_content)
        for path, content in self.contents.items():
            if (
                path.suffix == FileSuffix.PYTHON
                and content not in known
                and self.is_text(content)
                and self.declares_utf_8(content)
            ):
                known[content] = ParsedSource(
                    content.decode(UTF_8).removeprefix("\ufeff")
                )
        return known

    @staticmethod
    def is_text(content: bytes) -> bool:
        """
        :param content: A file's content.
        :return: Whether it is UTF-8.
        """
        return content.decode(UTF_8, "replace").encode(UTF_8) == content

    @staticmethod
    def declares_utf_8(content: bytes) -> bool:
        """
        :param content: The content of a Python file that is UTF-8 text.
        :return: Whether Python reads it as such, as no comment names another encoding.
        """
        try:
            declared, _ = tokenize.detect_encoding(BytesIO(content).readline)
        except SyntaxError:
            return False
        return codecs.lookup(declared.removesuffix(BYTE_ORDER_MARK_SUFFIX)) == (
            codecs.lookup(UTF_8)
        )

    @cached_property
    def unreadable_files(self) -> tuple[UnreadableFile, ...]:
        """
        The Python files whose definitions cannot be read, ordered by path.
        """
        return tuple(
            UnreadableFile(path, self.reason_unread(path))
            for path in self.contents
            if path.suffix == FileSuffix.PYTHON
            and not (path in self.sources and self.sources[path].parses)
        )

    def reason_unread(self, path: PurePosixPath) -> UnreadableFileReason:
        """
        :param path: A Python file whose definitions cannot be read.
        :return: Why.
        """
        if path in self.tree.symbolic_links:
            return UnreadableFileReason.SYMBOLIC_LINK
        if path in self.sources:
            return (
                UnreadableFileReason.TOO_DEEPLY_NESTED
                if self.sources[path].is_too_deeply_nested
                else UnreadableFileReason.NOT_PYTHON
            )
        return UnreadableFileReason.NOT_UTF_8

    @cached_property
    def import_roots(self) -> ImportRoots:
        """
        The directories the commit's modules are imported from.
        """
        return ImportRoots.from_project_files(
            self.tree.file_paths,
            {
                path: content.decode(UTF_8) if self.is_text(content) else None
                for path, content in self.contents.items()
                if path.name == WorkspaceLocation.METADATA.name
            },
        )

    @cached_property
    def modules(self) -> Mapping[PurePosixPath, SourceModule]:
        """
        Every file that parses, by path; the other commit's own where both hold it the
        same under the same dotted path.
        """
        others = {} if self.other is None else self.other.modules
        modules: dict[PurePosixPath, SourceModule] = {}
        for file, source in self.sources.items():
            if not source.parses:
                continue
            module = SourceModule(source, file, self.import_roots.module_path(file))
            known = others.get(file)
            is_known = (
                known is not None
                and known.source is source
                and known.path == module.path
            )
            modules[file] = known if is_known else module
        return modules

    @cached_property
    def resolver(self) -> CommitImportResolver:
        """
        What follows the imports of the commit's files.
        """
        declared: dict[str, tuple[ModuleScopes, ...]] = {}
        for file, module in self.modules.items():
            for path in self.import_roots.declared_paths(file):
                declared[path.name] = (*declared.get(path.name, ()), module.scopes)
        return CommitImportResolver(
            modules=declared,
            files={file: module.scopes for file, module in self.modules.items()},
            undeclared=frozenset(
                module.path.name
                for module in self.modules.values()
                if module.path.import_root is None
            ),
            unreadable={
                path.name: unreadable.file
                for unreadable in self.unreadable_files
                for path in (
                    self.import_roots.module_path(unreadable.file),
                    *self.import_roots.declared_paths(unreadable.file),
                )
            },
            possible=frozenset(
                name
                for path in (
                    *(
                        path
                        for path in self.contents
                        if path.suffix == FileSuffix.PYTHON
                    ),
                    *self.tree.symbolic_links,
                )
                for name in self.import_roots.possible_paths(path)
            ),
        )

    @cached_property
    def readings(self) -> Mapping[PurePosixPath, FileReading]:
        """
        The definitions of every file that parses, by path.
        """
        return {
            file: self.known_reading(module)
            or FileReading.from_module(module, self.resolver)
            for file, module in self.modules.items()
        }

    def known_reading(self, module: SourceModule) -> FileReading | None:
        """
        :param module: A file of the commit.
        :return: The other commit's reading of it, ``None`` when that commit holds the
            file differently or one of its imports refers to something else there.
        """
        if self.other is None or self.other.modules.get(module.file) is not module:
            return None
        reading = self.other.readings[module.file]
        return reading if reading.holds_under(self.resolver) else None
