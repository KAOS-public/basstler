"""
The Python modules of one commit, parsed, named and resolved.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.module_paths import ImportRoots
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.resolution import CommitImportResolver, ModuleScopes
from basstler.code_catalogue.source_module import SourceModule
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_tree import CommitTree
from basstler.locations import FileSuffix, WorkspaceLocation
from basstler.text_file import UTF_8

# %% reading a commit


@dataclass(frozen=True)
class CommitModuleReader:
    """
    Reads the modules of one commit, taken from the reader of its definitions' catalogue
    on ``experiment/definition-catalogue``.
    """

    tree: CommitTree
    """
    The commit's files.
    """

    other: CommitModuleReader | None = None
    """
    The reader of another commit, whose readings are reused for the files both hold the
    same; ``None`` to read every file.
    """

    @classmethod
    def at_revision(
        cls,
        git: GitCommandRunner,
        revision: str,
        other: CommitModuleReader | None = None,
    ) -> CommitModuleReader:
        """
        :param git: The checkout holding the commit.
        :param revision: The commit, by any name git resolves.
        :param other: As :attr:`other`.
        :return: The reader of its modules.
        :raises GitCommandFailed: If the name resolves to no commit.
        """
        return cls(CommitTree(git, git.commit_at(f"{revision}^{{commit}}")), other)

    @cached_property
    def contents(self) -> Mapping[PurePosixPath, bytes]:
        """
        The content of every Python file and project file of the commit, by path.
        """
        files = self.tree.committed_files
        return {
            path: files[path].content
            for path in sorted(files)
            if path.suffix == FileSuffix.PYTHON
            or path.name == WorkspaceLocation.METADATA.name
        }

    @cached_property
    def symbolic_links(self) -> frozenset[PurePosixPath]:
        """
        The paths of the commit's symbolic links.
        """
        return frozenset(
            path
            for path, file in self.tree.committed_files.items()
            if file.is_symbolic_link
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
            and path not in self.symbolic_links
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

    @cached_property
    def unreadable_files(self) -> frozenset[PurePosixPath]:
        """
        The Python files whose definitions cannot be read.
        """
        return frozenset(
            path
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
                path.name: unreadable
                for unreadable in sorted(self.unreadable_files)
                for path in (
                    self.import_roots.module_path(unreadable),
                    *self.import_roots.declared_paths(unreadable),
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
                    *self.symbolic_links,
                )
                for name in self.import_roots.possible_paths(path)
            ),
        )
