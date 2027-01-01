"""
The names a module binds to the subclasses of a class, read without importing the
module.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Container, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import libcst
from libcst.helpers import get_full_name_for_node

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.syntax import BodySyntax
from basstler.locations import PackageLocation
from basstler.package_map import Workspace

# %% modules found by name


@dataclass(frozen=True, kw_only=True)
class ImportableSourceFile(EditablePythonSourceFile):
    """
    The source file of a module inside a package, installed or not.
    """

    @classmethod
    def from_module(
        cls, *, dotted_name: str, source_directories: tuple[Path, ...]
    ) -> ImportableSourceFile | None:
        """
        :param dotted_name: The absolute name of a module.
        :param source_directories: Directories holding packages, searched before the
            installed ones.
        :return: Its source file, ``None`` unless it is one inside a package found there
            or installed here.
        """
        package, *submodules = dotted_name.split(".")
        if not submodules:
            return None
        locations = [directory / package for directory in source_directories]
        specification = importlib.util.find_spec(package)
        if specification is not None:
            locations += map(Path, specification.submodule_search_locations or [])
        for location in locations:
            base = location.joinpath(*submodules)
            for candidate in (base.with_suffix(".py"), base / "__init__.py"):
                if candidate.is_file():
                    return cls(path=candidate)
        return None


# %% the names


@dataclass(kw_only=True)
class SubclassNameFinder:
    """
    Finds the names modules bind to the subclasses of one class, which they define or
    import by absolute name, reading only the modules a name asked about leads to.
    """

    base_class: type
    """
    The class whose subclasses are looked for.
    """

    source_directories: tuple[Path, ...] = field(
        default_factory=lambda: (
            Workspace(root=PackageLocation.SOURCE_TREE.value).source_directories
        )
    )
    """
    The directories whose packages are read whether or not they are installed.
    """

    statements_by_module: dict[str, Sequence[libcst.CSTNode]] = field(
        default_factory=dict
    )
    """
    The statements of each module read so far, by its absolute name.
    """

    bindings: dict[tuple[str, str], bool] = field(default_factory=dict)
    """
    Whether a module binds a name to a subclass, by module name and that name.
    """

    def names_in(self, *, module: libcst.Module) -> frozenset[str]:
        """
        :return: The names *module* binds to a subclass of :attr:`base_class`.
        """
        statements = BodySyntax(body=module).statements
        return frozenset(
            name
            for statement in statements
            for name in self.bound_names(statement=statement)
            if self.binds_subclass(statements=statements, name=name)
        )

    def names_in_module(self, *, dotted_name: str) -> frozenset[str]:
        """
        :param dotted_name: The absolute name of a module.
        :return: The names it binds to a subclass of :attr:`base_class`; none where its
            source is not found.
        """
        return frozenset(
            name
            for statement in self.statements_of(dotted_name=dotted_name)
            for name in self.bound_names(statement=statement)
            if self.module_binds_subclass(dotted_name=dotted_name, name=name)
        )

    def bound_names(self, *, statement: libcst.CSTNode) -> dict[str, str]:
        """
        :return: The names *statement* defines as a class or imports by absolute name,
            each mapped to its name where it comes from.
        """
        if isinstance(statement, libcst.ClassDef):
            return {statement.name.value: statement.name.value}
        if (
            not isinstance(statement, libcst.ImportFrom)
            or statement.relative
            or statement.module is None
            or isinstance(statement.names, libcst.ImportStar)
        ):
            return {}
        return {
            alias.evaluated_alias or alias.evaluated_name: alias.evaluated_name
            for alias in statement.names
        }

    def binds_subclass(
        self, *, statements: Sequence[libcst.CSTNode], name: str
    ) -> bool:
        """
        :param statements: The statements of a module.
        :return: Whether one of them binds *name* to a subclass of :attr:`base_class`.
        """
        for position, statement in enumerate(statements):
            original = self.bound_names(statement=statement).get(name)
            if original is None:
                continue
            if isinstance(statement, libcst.ImportFrom):
                if self.module_binds_subclass(
                    dotted_name=get_full_name_for_node(statement.module), name=original
                ):
                    return True
                continue
            for base in statement.bases:
                base_name = get_full_name_for_node(base.value)
                if base_name == self.base_class.__name__ or self.binds_subclass(
                    statements=statements[:position], name=base_name
                ):
                    return True
        return False

    def module_binds_subclass(self, *, dotted_name: str, name: str) -> bool:
        """
        :param dotted_name: The absolute name of a module.
        :return: Whether it binds *name* to a subclass of :attr:`base_class`; not so
            while that is still being read in an import cycle.
        """
        key = (dotted_name, name)
        if key not in self.bindings:
            self.bindings[key] = False
            self.bindings[key] = self.binds_subclass(
                statements=self.statements_of(dotted_name=dotted_name), name=name
            )
        return self.bindings[key]

    def statements_of(self, *, dotted_name: str) -> Sequence[libcst.CSTNode]:
        """
        :param dotted_name: The absolute name of a module.
        :return: Its statements; none where its source is not found.
        """
        if dotted_name not in self.statements_by_module:
            source_file = ImportableSourceFile.from_module(
                dotted_name=dotted_name, source_directories=self.source_directories
            )
            self.statements_by_module[dotted_name] = (
                ()
                if source_file is None
                else BodySyntax(body=source_file.parse()).statements
            )
        return self.statements_by_module[dotted_name]


@dataclass(frozen=True, kw_only=True)
class SubclassNames(Container[str]):
    """
    The names one module binds to a subclass, each looked up when asked about.
    """

    finder: SubclassNameFinder
    """
    Looks the names up.
    """

    statements: Sequence[libcst.CSTNode]
    """
    The statements of the module.
    """

    def __contains__(self, name: object) -> bool:
        return self.finder.binds_subclass(statements=self.statements, name=name)
