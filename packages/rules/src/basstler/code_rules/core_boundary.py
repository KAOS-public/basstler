"""
Finds the imports that cross a distribution's core boundary when a module is loaded.

Moved from krrood's development tools :cite:`krrood`.
"""

from __future__ import annotations

import ast
import functools
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import override

from krrood.source_analysis.import_graph import (
    ModuleGraph,
    ModuleImport,
    ModuleLevelImportFinder,
)
from krrood.source_analysis.import_graph import PythonSourceFile as PythonFileName
from pydantic import Field

from basstler.code_rules.checker import CodeRuleChecker, CodeRuleViolation
from basstler.code_rules.package_boundaries import InstalledLibraries
from basstler.code_rules.source_project import SourceProject
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration
from basstler.package_map import RequirementSpecifier
from basstler.python_module import PythonModule
from basstler.python_source_file import PythonSourceFile

# %% what a distribution declares


class SourceLayout(PathEnumeration):
    """
    The directories a distribution lays its packages out in.
    """

    SOURCE_DIRECTORY = Path("src")
    """
    The directory holding the packages of a src layout.
    """


class CoreDeclaration(ValidatedJSONModel):
    """
    The ``[tool.basstler.core-boundary]`` table of a ``pyproject.toml``.
    """

    core: tuple[str, ...] = ()
    """
    The dotted names of the packages and modules core consists of; empty for a
    distribution declaring none.
    """

    dependencies: tuple[str, ...] = ()
    """
    The distributions core may load, without what they require in turn.
    """


class BasstlerTools(ValidatedJSONModel):
    """
    The ``[tool.basstler]`` table of a ``pyproject.toml``.
    """

    core_boundary: CoreDeclaration = Field(
        default_factory=CoreDeclaration, alias="core-boundary"
    )
    """
    The core the distribution declares.
    """


class DistributionTools(ValidatedJSONModel):
    """
    The ``[tool]`` table of a ``pyproject.toml``.
    """

    basstler: BasstlerTools = Field(default_factory=BasstlerTools)
    """
    What the distribution states for basstler's own tools.
    """


class DistributionProject(ValidatedJSONModel):
    """
    The ``[project]`` table of a ``pyproject.toml``.
    """

    name: str = ""
    """
    The distribution's name; empty where the file builds none.
    """

    optional_dependencies: Mapping[str, tuple[str, ...]] = Field(
        default_factory=dict, alias="optional-dependencies"
    )
    """
    The requirement specifiers of each extra.
    """


class DistributionMetadata(ValidatedJSONModel):
    """
    The part of a distribution's ``pyproject.toml`` the core boundary is read from.
    """

    project: DistributionProject = Field(default_factory=DistributionProject)
    """
    Its ``[project]`` table.
    """

    tool: DistributionTools = Field(default_factory=DistributionTools)
    """
    Its ``[tool]`` table.
    """


# %% the boundary


@dataclass(frozen=True, kw_only=True, eq=False)
class CoreBoundary:
    """
    A distribution's core and the distributions core may load. Every module of the
    distribution its declaration does not name is outside core.
    """

    metadata: DistributionMetadata
    """
    What the distribution declares.
    """

    graph: ModuleGraph
    """
    The distribution's modules.
    """

    installed_libraries: InstalledLibraries = field(default_factory=InstalledLibraries)
    """
    The libraries installed, which the imported ones are mapped to.
    """

    @staticmethod
    @functools.cache
    def from_directory(*, directory: Path) -> CoreBoundary | None:
        """
        :param directory: A directory holding a ``pyproject.toml``.
        :return: The boundary it declares; none if it declares no core.
        """
        metadata = DistributionMetadata.from_json(
            data=SourceProject(directory=directory).tables
        )
        core = metadata.tool.basstler.core_boundary.core
        if not core:
            return None
        source_directory = directory / SourceLayout.SOURCE_DIRECTORY
        if not source_directory.is_dir():
            source_directory = directory
        top_level_packages = {
            PythonModule.from_dotted_name(dotted_name=module).parts[0]
            for module in core
        }
        return CoreBoundary(
            metadata=metadata,
            graph=ModuleGraph.from_packages(
                package_directories=[
                    source_directory / package for package in sorted(top_level_packages)
                ]
            ),
        )

    @property
    def distribution(self) -> str:
        """
        The canonical name of the distribution.
        """
        return InstalledLibraries.canonical_distribution_name(
            name=self.metadata.project.name
        )

    def includes_module(self, *, module: str) -> bool:
        """
        :param module: The dotted name of one of the distribution's modules.
        :return: Whether it is part of core: a module core names, one below it, or a
            package above it, which loading it loads.
        """
        return any(
            module == core_module
            or module.startswith(f"{core_module}.")
            or core_module.startswith(f"{module}.")
            for core_module in self.metadata.tool.basstler.core_boundary.core
        )

    def extras_installing(self, *, distributions: frozenset[str]) -> list[str]:
        """
        :param distributions: Canonical names of distributions.
        :return: The extras of the distribution requiring one of them, in name order.
        """
        return sorted(
            extra
            for extra, requirements in self.metadata.project.optional_dependencies.items()
            if not distributions.isdisjoint(
                InstalledLibraries.canonical_distribution_name(
                    name=RequirementSpecifier(text=requirement).distribution_name
                )
                for requirement in requirements
            )
        )

    @cached_property
    def allowed_distributions(self) -> frozenset[str]:
        """
        The canonical names of the distribution itself, of the dependencies core
        declares and of every installed distribution they require.
        """
        return self.installed_libraries.resolve_required_distributions(
            names=self.metadata.tool.basstler.core_boundary.dependencies
        ) | {self.distribution}

    def imports(self, *, module: str) -> tuple[ModuleImport, ...]:
        """
        :param module: The dotted name of one of the distribution's modules.
        :return: What loading it loads: the distribution's own modules, the top-level
            packages of others, and the modules of others that share its namespace.
        """
        path = self.graph.paths[module]
        finder = ModuleLevelImportFinder()
        finder.visit(PythonSourceFile(path=path).syntax_tree())
        package = (
            module
            if path.name == PythonFileName.PACKAGE_INITIALIZER
            else module.rpartition(".")[0]
        )
        return tuple(
            ModuleImport(statement=statement, module=loaded)
            for statement in finder.imports
            for loaded in (
                *self.graph.loaded_modules(statement=statement, package=package),
                *self.namespace_neighbours(statement=statement),
            )
        )

    def namespace_neighbours(
        self, *, statement: ast.Import | ast.ImportFrom
    ) -> Iterator[str]:
        """
        :param statement: An import statement of one of the distribution's modules.
        :return: The modules it names that lie in a package of the distribution but are
            none of its modules, so another distribution has to provide them.
        """
        if isinstance(statement, ast.Import):
            names = [alias.name for alias in statement.names]
        elif statement.level > 0:
            return
        elif self.is_namespace(package=statement.module):
            names = [f"{statement.module}.{alias.name}" for alias in statement.names]
        else:
            names = [statement.module]
        for name in names:
            if (
                name.partition(".")[0] in self.graph.top_level_packages
                and name not in self.graph.paths
                and not self.is_namespace(package=name)
            ):
                yield name

    def is_namespace(self, *, package: str) -> bool:
        """
        :param package: The dotted name of a package.
        :return: Whether the distribution has modules below it but no initializer of it,
            so other distributions can add modules to it.
        """
        return package not in self.graph.paths and any(
            module.startswith(f"{package}.") for module in self.graph.paths
        )

    def disallowed_distributions(self, *, module: str) -> frozenset[str]:
        """
        :param module: A top-level package outside the distribution, or a module of
            another distribution that shares its namespace.
        :return: The canonical names of the installed distributions providing it that
            core may not load, or the module's own where none is installed; empty for
            the standard library.
        """
        if module in sys.stdlib_module_names:
            return frozenset()
        provided_by = self.providing_distributions(
            module=PythonModule.from_dotted_name(dotted_name=module)
        )
        if provided_by & self.allowed_distributions:
            return frozenset()
        return provided_by or frozenset(
            {InstalledLibraries.canonical_distribution_name(name=module)}
        )

    def providing_distributions(self, *, module: PythonModule) -> frozenset[str]:
        """
        :param module: A module outside the distribution.
        :return: The canonical names of the installed distributions providing it.
        """
        if str(module.top_level_package) not in self.graph.top_level_packages:
            return self.installed_libraries.distributions_providing_package(
                package=module
            )
        installed = self.installed_libraries.distributions_providing_module(
            module=module
        )
        return installed or frozenset(
            InstalledLibraries.canonical_distribution_name(
                name=project.metadata.project.name
            )
            for project in self.source_projects_holding(module=module)
        )

    @staticmethod
    def source_projects_holding(*, module: PythonModule) -> Iterator[SourceProject]:
        """
        :param module: A module.
        :return: The projects whose source trees, on Python's import path, hold it.
        """
        for directory in sys.path:
            path = Path(directory).resolve() / module.path
            if not path.is_dir() and not path.with_suffix(".py").is_file():
                continue
            project = SourceProject.from_source_file(path=path)
            if project is not None:
                yield project

    def distributions_loaded_beyond_core(self, *, module: str) -> frozenset[str]:
        """
        :param module: The dotted name of one of the distribution's modules.
        :return: The disallowed distributions that loading it loads, through any chain
            of module-level imports.
        """
        reached: set[str] = set()
        visited: set[str] = set()
        pending = [module]
        while pending:
            current = pending.pop()
            if current in visited:
                continue
            visited.add(current)
            for loaded in self.imports(module=current):
                if loaded.module in self.graph.paths:
                    pending.append(loaded.module)
                else:
                    reached |= self.disallowed_distributions(module=loaded.module)
        return frozenset(reached)

    def describe_crossing(self, *, loaded: list[str]) -> str | None:
        """
        :param loaded: The modules one import statement of a core module loads.
        :return: Why running the statement when the module is loaded crosses the
            boundary; none if it does not.
        """
        outside_core = [
            module
            for module in loaded
            if module in self.graph.paths and not self.includes_module(module=module)
        ]
        if outside_core:
            return self.describe_module_crossing(modules=outside_core)
        external = {
            module: distributions
            for module in loaded
            if module not in self.graph.paths
            and (distributions := self.disallowed_distributions(module=module))
        }
        if not external:
            return None
        distributions = frozenset().union(*external.values())
        extras = self.extras_installing(distributions=distributions)
        installed_by = (
            f" (installed by the {', '.join(extras)} extra)" if extras else ""
        )
        return (
            f"imports `{', '.join(external)}` from {', '.join(sorted(distributions))}, "
            f"which is not a core dependency{installed_by}"
        )

    def describe_module_crossing(self, *, modules: list[str]) -> str:
        """
        :param modules: Modules of the distribution outside core that one import
            statement loads, the imported one last.
        :return: Which module is outside core, and what loading it loads.
        """
        distributions = frozenset().union(
            *(
                self.distributions_loaded_beyond_core(module=module)
                for module in modules
            )
        )
        loading = (
            f" and loads {', '.join(sorted(distributions))}" if distributions else ""
        )
        return f"imports `{modules[-1]}`, which is not core{loading}"


# %% the checker


@dataclass(frozen=True, kw_only=True)
class CoreBoundaryChecker(CodeRuleChecker):
    """
    Finds the imports a core module runs when it is loaded that load a module outside
    core or a distribution core may not load.

    A file of a distribution that declares no core is not checked.
    """

    @override
    def violations(self, *, path: Path) -> Iterator[CodeRuleViolation]:
        source = path.resolve()
        project = SourceProject.from_source_file(path=source)
        if project is None:
            return
        boundary = CoreBoundary.from_directory(directory=project.directory)
        if boundary is None:
            return
        module = boundary.graph.module_name(path=source)
        if module is None or not boundary.includes_module(module=module):
            return
        loaded_by_statement: dict[ast.stmt, list[str]] = {}
        for loaded in boundary.imports(module=module):
            loaded_by_statement.setdefault(loaded.statement, []).append(loaded.module)
        for statement, modules in loaded_by_statement.items():
            description = boundary.describe_crossing(loaded=modules)
            if description is None:
                continue
            yield CodeRuleViolation(
                path=path,
                first_line=statement.lineno,
                last_line=statement.end_lineno,
                description=f"{description}; import it inside the functions that need it",
            )
