"""
Finds imports that cross from one distribution into another it does not list, or into a
third-party library it does not require.
"""

from __future__ import annotations

import ast
import importlib.metadata
import re
import sys
import tempfile
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from types import TracebackType

from basstler.class_property import classproperty
from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.directory_tree import DirectoryTree
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, WorktreeAction
from basstler.locations import PackageLocation, WorkspaceLocation
from basstler.python_module import PythonModule
from basstler.python_source_file import PythonSourceFile
from basstler.package_map import REQUIREMENT_NAME, Workspace
from basstler.regular_expression import (
    Anchor,
    CharacterSet,
    RegularExpression,
    Separator,
)
from basstler.git_vocabulary.option import GitOption

# %% imports


@dataclass(frozen=True, order=True, kw_only=True)
class HasImportedModule:
    """
    Something that names a module of a distribution another module imports.
    """

    imported_module: PythonModule
    """
    The module imported, relative to ``basstler``.
    """


@dataclass(frozen=True, kw_only=True)
class ImportStatement:
    """
    An absolute import statement, for one imported module.
    """

    first_line: int
    """
    The line the statement starts on, counted from one.
    """

    last_line: int
    """
    The line the statement ends on, counted from one.
    """

    module: PythonModule
    """
    The module imported, or read from, as the statement spells it.
    """

    names: tuple[str, ...]
    """
    The names a ``from`` import takes from :attr:`module`; none for a plain import.
    """


@dataclass(frozen=True, kw_only=True)
class FileImports:
    """
    The absolute imports of one source file, parsed once for all that is asked of them.
    """

    path: Path
    """
    The Python source file.
    """

    @cached_property
    def statements(self) -> tuple[ImportStatement, ...]:
        """
        Each absolute import of the file, one per imported module, in the order written.
        """
        return tuple(
            sorted(self.read_statements(), key=lambda statement: statement.first_line)
        )

    def read_statements(self) -> Iterator[ImportStatement]:
        """
        :return: Each absolute import of the file, one per imported module.
        """
        for node in ast.walk(PythonSourceFile(path=self.path).syntax_tree()):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield self.statement_at(node=node, module_name=alias.name, names=())
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                yield self.statement_at(
                    node=node,
                    module_name=node.module,
                    names=tuple(alias.name for alias in node.names),
                )

    @staticmethod
    def statement_at(
        *, node: ast.Import | ast.ImportFrom, module_name: str, names: tuple[str, ...]
    ) -> ImportStatement:
        """
        :param node: The statement in the file's syntax tree.
        :param module_name: The module it imports, or reads *names* from.
        :param names: The names it takes from that module.
        :return: The statement, for that module.
        """
        return ImportStatement(
            first_line=node.lineno,
            last_line=node.end_lineno,
            module=PythonModule.from_dotted_name(dotted_name=module_name),
            names=names,
        )


@dataclass(frozen=True, kw_only=True)
class ModuleImport(HasImportedModule):
    """
    One module of the package that an import statement imports.
    """

    statement: ImportStatement
    """
    The statement importing it.
    """


@dataclass(frozen=True, order=True, kw_only=True)
class ImportCrossing(ABC):
    """
    A module importing something its own distribution may not.
    """

    importing_module: PythonModule
    """
    The module holding the import, relative to ``basstler``.
    """

    @abstractmethod
    def new_import_message(self) -> str:
        """
        :return: The error reporting that the module newly holds this import.
        """


@dataclass(frozen=True, order=True, kw_only=True)
class BoundaryCrossing(HasImportedModule, ImportCrossing):
    """
    A module importing a module of a distribution its own distribution does not list.
    """

    def new_import_message(self) -> str:
        return (
            f"{self.importing_module.absolute} newly imports "
            f"{self.imported_module.absolute} across a distribution boundary; "
            "move the code or the import"
        )


@dataclass(frozen=True, order=True, kw_only=True)
class LibraryCrossing(ImportCrossing):
    """
    A module importing a third-party library its own distribution does not require.
    """

    imported_library: PythonModule
    """
    The top-level package imported.
    """

    def new_import_message(self) -> str:
        return (
            f"{self.importing_module.absolute} newly imports the library "
            f"{self.imported_library}, which its distribution does not require; "
            "require it in the distribution's pyproject.toml or move the import"
        )


@dataclass(frozen=True, kw_only=True)
class ModuleRenames:
    """
    The modules of the package a change moved.
    """

    new_module_by_old_module: Mapping[PythonModule, PythonModule]
    """
    Each moved module, relative to ``basstler``, as it was before the change and as it
    is after.
    """

    def current_module(self, *, module: PythonModule) -> PythonModule:
        """
        :param module: A module as it was before the change.
        :return: It as it is after the change; *module* itself when it did not move.
        """
        return self.new_module_by_old_module.get(module, module)


@dataclass(frozen=True, kw_only=True)
class PackageCrossings:
    """
    Every boundary crossing of one checkout of the package.
    """

    crossings: tuple[BoundaryCrossing, ...]
    """
    The crossings of distributions, each once, ordered by importing and then imported
    module.
    """

    library_crossings: tuple[LibraryCrossing, ...] = ()
    """
    The crossings of libraries, each once, ordered by importing module and then library.
    """

    @property
    def all_crossings(self) -> tuple[ImportCrossing, ...]:
        """
        The crossings of distributions, then those of libraries.
        """
        return (*self.crossings, *self.library_crossings)

    def added_since(self, *, base: PackageCrossings) -> tuple[ImportCrossing, ...]:
        """
        :param base: The crossings of the checkout this one is compared with.
        :return: The crossings this checkout has and *base* does not.
        """
        return tuple(
            crossing
            for crossing in self.all_crossings
            if crossing not in base.all_crossings
        )

    def renamed(self, *, renames: ModuleRenames) -> PackageCrossings:
        """
        :param renames: The modules a change moved.
        :return: These crossings, with each module named as it is after the change.
        """
        return PackageCrossings(
            crossings=tuple(
                BoundaryCrossing(
                    importing_module=renames.current_module(
                        module=crossing.importing_module
                    ),
                    imported_module=renames.current_module(
                        module=crossing.imported_module
                    ),
                )
                for crossing in self.crossings
            ),
            library_crossings=tuple(
                LibraryCrossing(
                    importing_module=renames.current_module(
                        module=crossing.importing_module
                    ),
                    imported_library=crossing.imported_library,
                )
                for crossing in self.library_crossings
            ),
        )


# %% installed libraries

EXTRA_MARKER = RegularExpression.sequence(
    Anchor.WORD_BOUNDARY,
    "extra",
    Separator.WHITESPACE.zero_or_more(),
    "==",
).compiled()
"""
The environment marker of a requirement that only an extra brings in.

>>> EXTRA_MARKER.search("email-validator; extra == 'email'") is not None
True
"""


@dataclass(frozen=True, kw_only=True)
class InstalledLibraries:
    """
    The distributions installed in the running environment and what each requires.
    """

    @classproperty
    def name_separators(cls) -> re.Pattern[str]:
        """
        A run of the characters a distribution's name is spelled with between its words.

        >>> InstalledLibraries.name_separators.findall("typing_extensions.zope")
        ['_', '.']
        """
        return CharacterSet.any_of("-_.").one_or_more().compiled()

    @staticmethod
    def canonical_distribution_name(*, name: str) -> str:
        """
        :param name: A distribution's name as any requirement or metadata spells it.
        :return: The name with runs of ``-``, ``_`` and ``.`` read as one ``-``, in lower
            case.
        """
        return InstalledLibraries.name_separators.sub("-", name).lower()

    @cached_property
    def distributions_by_package(self) -> Mapping[str, frozenset[str]]:
        """
        The names of the distributions providing each top-level importable package.
        """
        return {
            package: frozenset(
                self.canonical_distribution_name(name=name) for name in names
            )
            for package, names in importlib.metadata.packages_distributions().items()
        }

    @cached_property
    def requirements_by_distribution(self) -> Mapping[str, frozenset[str]]:
        """
        The names of the distributions each installed distribution requires, without
        those only an extra requires.
        """
        return {
            self.canonical_distribution_name(
                name=distribution.metadata["Name"]
            ): frozenset(
                self.canonical_distribution_name(
                    name=REQUIREMENT_NAME.match(requirement).group()
                )
                for requirement in distribution.requires or ()
                if not EXTRA_MARKER.search(requirement)
            )
            for distribution in importlib.metadata.distributions()
        }

    def distributions_providing_package(
        self, *, package: PythonModule
    ) -> frozenset[str]:
        """
        :param package: A top-level importable package.
        :return: The distributions providing it; none when it is installed nowhere.
        """
        return self.distributions_by_package.get(str(package), frozenset())

    def distributions_providing_module(self, *, module: PythonModule) -> frozenset[str]:
        """
        :param module: A module of a package that several distributions may share.
        :return: The distributions whose installed files hold it; none for one installed
            from its source tree, which lists no files.
        """
        path = module.path
        return frozenset(
            self.canonical_distribution_name(name=distribution.metadata["Name"])
            for distribution in importlib.metadata.distributions()
            if any(
                file.is_relative_to(path) or file == path.with_suffix(".py")
                for file in distribution.files or ()
            )
        )

    def resolve_required_distributions(self, *, names: Iterable[str]) -> frozenset[str]:
        """
        :param names: Names of distributions, as a ``pyproject.toml`` spells them.
        :return: Them and every distribution they require in turn, each canonically
            named.
        """
        closure: set[str] = set()
        pending = [self.canonical_distribution_name(name=name) for name in names]
        while pending:
            name = pending.pop()
            if name in closure:
                continue
            closure.add(name)
            pending.extend(self.requirements_by_distribution.get(name, ()))
        return frozenset(closure)


# %% the checker


@dataclass(frozen=True, kw_only=True)
class PackageBoundaryChecker(CodeRuleChecker):
    """
    Reports an import of a distribution the importing module's distribution does not
    list.
    """

    workspace: Workspace = field(
        default_factory=lambda: Workspace(root=PackageLocation.SOURCE_TREE.value)
    )
    """
    The distributions checked; files outside their parts of ``basstler`` are not.
    """

    installed_libraries: InstalledLibraries = field(default_factory=InstalledLibraries)
    """
    The libraries installed, which the imported ones are mapped to.
    """

    @cached_property
    def namespace_root(self) -> PythonModule:
        """
        The package every distribution's modules lie in.
        """
        return PythonModule.from_dotted_name(dotted_name=PackageLocation.DIRECTORY.name)

    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        module = self.module_of_file(path=path)
        if module is None:
            return
        imports = FileImports(path=path)
        importing = self.workspace.package_map.claiming(module=module.dotted_name)
        for crossing in self.crossings(imports=imports):
            imported = self.workspace.package_map.claiming(
                module=crossing.imported_module.dotted_name
            )
            yield CodeRuleViolation(
                path=path,
                first_line=crossing.statement.first_line,
                last_line=crossing.statement.last_line,
                description=f"{importing.distribution} imports {crossing.imported_module.absolute} "
                f"from {imported.distribution}, which its pyproject.toml does not list; "
                "move the code or the import",
            )
        for statement in self.library_crossings(imports=imports):
            yield CodeRuleViolation(
                path=path,
                first_line=statement.first_line,
                last_line=statement.last_line,
                description=f"{importing.distribution} imports {statement.module.top_level_package}"
                ", which neither its pyproject.toml nor a distribution it lists "
                "requires; require it there or move the import",
            )

    def package_crossings(self) -> PackageCrossings:
        """
        :return: The crossings of every module of :attr:`workspace`.
        """
        modules = {
            FileImports(path=path): module
            for directory in self.workspace.namespace_package.directories
            for path in directory.rglob("*.py")
            if (module := self.module_of_file(path=path)) is not None
        }
        return PackageCrossings(
            crossings=tuple(
                sorted(
                    {
                        BoundaryCrossing(
                            importing_module=module,
                            imported_module=crossing.imported_module,
                        )
                        for imports, module in modules.items()
                        for crossing in self.crossings(imports=imports)
                    }
                )
            ),
            library_crossings=tuple(
                sorted(
                    {
                        LibraryCrossing(
                            importing_module=module,
                            imported_library=crossing.module.top_level_package,
                        )
                        for imports, module in modules.items()
                        for crossing in self.library_crossings(imports=imports)
                    }
                )
            ),
        )

    def module_renames(
        self, *, git: GitCommandRunner, base_commit: GitCommit
    ) -> ModuleRenames:
        """
        :param git: The checkout of the package.
        :param base_commit: The commit the checked out package is compared with.
        :return: The modules of :attr:`workspace` git detects as moved since
            *base_commit*.
        """
        listing = git.run(
            GitSubcommand.DIFF,
            GitOption.NAME_STATUS,
            GitOption.FIND_RENAMES,
            GitOption.RENAMES_ONLY,
            GitOption.RELATIVE,
            str(base_commit),
            SymbolicReference.HEAD,
            GitOption.END_OF_OPTIONS,
            str(self.workspace.root / WorkspaceLocation.PACKAGES),
        )
        new_module_by_old_module = {}
        for line in listing.splitlines():
            _, old_path, new_path = line.split("\t")
            old_module = self.module_of_file(path=git.working_directory / old_path)
            new_module = self.module_of_file(path=git.working_directory / new_path)
            if old_path.endswith(".py") and old_module and new_module:
                new_module_by_old_module[old_module] = new_module
        return ModuleRenames(new_module_by_old_module=new_module_by_old_module)

    def module_of_file(self, *, path: Path) -> PythonModule | None:
        """
        :param path: A Python source file.
        :return: The module it holds, relative to ``basstler``; none for a file outside
            every distribution's part of it.
        """
        source = path.resolve()
        directory = next(
            (
                directory.resolve()
                for directory in self.workspace.namespace_package.directories
                if source.is_relative_to(directory.resolve())
            ),
            None,
        )
        if directory is None:
            return None
        return PythonSourceFile(path=source).module_below(
            directory=directory, package=self.namespace_root
        )

    def crossings(self, *, imports: FileImports) -> Iterator[ModuleImport]:
        """
        :param imports: Those of a source file of a module some distribution claims.
        :return: Every import in it of a module of a distribution the module's own
            distribution does not list.
        """
        importing = self.workspace.package_map.claiming(
            module=self.module_of_file(path=imports.path).dotted_name
        )
        allowed = {importing.distribution, *importing.dependencies}
        for module_import in self.module_imports(imports=imports):
            imported = self.workspace.package_map.claiming(
                module=module_import.imported_module.dotted_name
            )
            if imported is None or imported.distribution in allowed:
                continue
            yield module_import

    def library_crossings(self, *, imports: FileImports) -> Iterator[ImportStatement]:
        """
        :param imports: Those of a source file of a module some distribution claims.
        :return: Every import in it of a library neither its own distribution nor a
            distribution it lists requires, directly or through what they require.
        """
        importing = self.workspace.package_map.claiming(
            module=self.module_of_file(path=imports.path).dotted_name
        )
        allowed = self.installed_libraries.resolve_required_distributions(
            names=self.workspace.package_map.libraries_required_by_distribution(
                distribution=importing.distribution
            )
        )
        for statement in self.library_imports(imports=imports):
            providers = self.installed_libraries.distributions_providing_package(
                package=statement.module.top_level_package
            )
            if not providers & allowed:
                yield statement

    def library_imports(self, *, imports: FileImports) -> Iterator[ImportStatement]:
        """
        :param imports: Those of a Python source file.
        :return: Every import in it of a package that is neither the standard library
            nor ``basstler``.
        """
        for statement in imports.statements:
            package = statement.module.top_level_package
            if package != self.namespace_root and str(package) not in (
                sys.stdlib_module_names
            ):
                yield statement

    def module_imports(self, *, imports: FileImports) -> Iterator[ModuleImport]:
        """
        :param imports: Those of a Python source file.
        :return: Every import in it of a module of the package.
        """
        for statement in imports.statements:
            if not statement.module.is_within(root=self.namespace_root):
                continue
            package = statement.module.relative_to(root=self.namespace_root)
            if not statement.names and package.parts:
                yield ModuleImport(imported_module=package, statement=statement)
            for name in statement.names:
                yield ModuleImport(
                    imported_module=self.resolve_imported_module(
                        package=package, name=name
                    ),
                    statement=statement,
                )

    def resolve_imported_module(
        self, *, package: PythonModule, name: str
    ) -> PythonModule:
        """
        :param package: The module, relative to ``basstler``, a ``from`` import reads
            from.
        :param name: A name it imports.
        :return: The module *name* is, when it is one, else *package*.
        """
        candidate = PythonModule(parts=(*package.parts, name), root=package.root)
        namespace_package = self.workspace.namespace_package
        if namespace_package.every(path=candidate.path) or namespace_package.every(
            path=candidate.path.with_suffix(".py")
        ):
            return candidate
        return package


# %% the package at another commit


@dataclass(kw_only=True)
class PackageAtCommit:
    """
    The workspace as one commit holds it, in a detached worktree removed on exit.
    """

    git: GitCommandRunner
    """
    The checkout the worktree is added to.
    """

    commit: GitCommit
    """
    The commit checked out.
    """

    workspace_root: Path
    """
    The workspace's root in :attr:`git`'s checkout.
    """

    directory: Path = field(init=False)
    """
    The worktree's root, once entered.
    """

    def __enter__(self) -> PackageBoundaryChecker | None:
        """
        :return: A checker of the workspace at :attr:`commit`, under the package map
            its distributions declare there; none when it holds no distributions.
        """
        self.directory = Path(tempfile.mkdtemp())
        with ExitStack() as removal_unless_added:
            removal_unless_added.push(self)
            self.git.run(
                GitSubcommand.WORKTREE,
                WorktreeAction.ADD,
                GitOption.DETACH,
                GitOption.QUIET,
                self.directory.as_posix(),
                str(self.commit),
            )
            removal_unless_added.pop_all()
        workspace = Workspace(
            root=self.directory
            / self.workspace_root.resolve().relative_to(
                self.git.working_directory.resolve()
            )
        )
        if not workspace.package_directories:
            return None
        return PackageBoundaryChecker(workspace=workspace)

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Remove the worktree, whether or not the workspace was read.
        """
        self.git.attempt(
            GitSubcommand.WORKTREE,
            WorktreeAction.REMOVE,
            GitOption.FORCE,
            str(self.directory),
        )
        DirectoryTree(root=self.directory).remove()
