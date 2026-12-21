"""
Every definition of one commit, read from its files without importing any of them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.definitions import DefinitionRecord
from basstler.code_catalogue.module_paths import ImportRoots
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.resolution import CommitImportResolver, ModuleScopes
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_tree import CommitTree
from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix, WorkspaceLocation
from basstler.text_file import UTF_8

# %% files left out


class UnreadableFileReason(StrEnum):
    """
    Why a file's definitions are not in the catalogue.
    """

    NOT_UTF_8 = "not UTF-8"
    """
    Its bytes are not UTF-8 text.
    """

    NOT_PYTHON = "not valid Python"
    """
    Its text does not parse.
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

    @classmethod
    def at_revision(cls, git: GitCommandRunner, revision: str) -> CommitCatalogueReader:
        """
        :param git: The checkout holding the commit.
        :param revision: The commit, by any name git resolves.
        :return: The reader of its catalogue.
        :raises GitCommandFailed: If the name resolves to no commit.
        """
        return cls(CommitTree(git, git.commit_at(f"{revision}^{{commit}}")))

    def catalogue(self) -> CommitCatalogue:
        """
        :return: The commit's catalogue.
        :raises GitCommandFailed: If the commit's files cannot be read.
        """
        return CommitCatalogue(
            self.tree.commit,
            tuple(
                definition
                for reader in self.linked_readers
                for definition in reader.definitions()
            ),
            self.unreadable_files,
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
        Every Python file that is UTF-8 text, parsed when first asked for.
        """
        return {
            path: ParsedSource(content.decode(UTF_8).removeprefix("\ufeff"))
            for path, content in self.contents.items()
            if path.suffix == FileSuffix.PYTHON and self.is_text(content)
        }

    @staticmethod
    def is_text(content: bytes) -> bool:
        """
        :param content: A file's content.
        :return: Whether it is UTF-8.
        """
        return content.decode(UTF_8, "replace").encode(UTF_8) == content

    @cached_property
    def unreadable_files(self) -> tuple[UnreadableFile, ...]:
        """
        The Python files whose definitions cannot be read, ordered by path.
        """
        return tuple(
            UnreadableFile(
                path,
                UnreadableFileReason.NOT_PYTHON
                if path in self.sources
                else UnreadableFileReason.NOT_UTF_8,
            )
            for path in self.contents
            if path.suffix == FileSuffix.PYTHON
            and not (path in self.sources and self.sources[path].parses)
        )

    @cached_property
    def import_roots(self) -> ImportRoots:
        """
        The directories the commit's modules are imported from.
        """
        return ImportRoots.from_project_files(
            self.tree.file_paths,
            {
                path: content.decode(UTF_8)
                for path, content in self.contents.items()
                if path.name == WorkspaceLocation.METADATA.name
            },
        )

    @cached_property
    def readers(self) -> tuple[DefinitionReader, ...]:
        """
        The reader of each file that parses, following no import into another file.
        """
        return tuple(
            DefinitionReader(source, path, self.import_roots.module_path(path))
            for path, source in self.sources.items()
            if source.parses
        )

    @cached_property
    def linked_readers(self) -> tuple[DefinitionReader, ...]:
        """
        The reader of each file that parses, following its imports through the commit.
        """
        modules: dict[str, tuple[ModuleScopes, ...]] = {}
        for reader in self.readers:
            if reader.module_path.import_root is not None:
                name = reader.module_path.name
                modules[name] = (*modules.get(name, ()), reader.module_scopes)
        resolver = CommitImportResolver(
            modules=modules,
            files={reader.file: reader.module_scopes for reader in self.readers},
            undeclared=frozenset(
                reader.module_path.name
                for reader in self.readers
                if reader.module_path.import_root is None
            ),
            unreadable={
                self.import_roots.module_path(unreadable.file).name: unreadable.file
                for unreadable in self.unreadable_files
            },
        )
        return tuple(
            DefinitionReader(reader.source, reader.file, reader.module_path, resolver)
            for reader in self.readers
        )
