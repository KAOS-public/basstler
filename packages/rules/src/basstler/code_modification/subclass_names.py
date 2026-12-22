"""
The names a module binds to the subclasses of a class, read without importing the
module.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path

import libcst
from libcst.helpers import get_full_name_for_node

from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.syntax import BodySyntax

# %% modules found by name


@dataclass(frozen=True, kw_only=True)
class ImportableSourceFile(EditablePythonSourceFile):
    """
    The source file of a module inside a package importable here.
    """

    @classmethod
    def from_module_name(cls, *, dotted_name: str) -> ImportableSourceFile | None:
        """
        :param dotted_name: The absolute name of a module.
        :return: Its source file, ``None`` unless it is one inside a package importable
            here.
        """
        package, *submodules = dotted_name.split(".")
        if not submodules:
            return None
        specification = importlib.util.find_spec(package)
        if specification is None or not specification.submodule_search_locations:
            return None
        for location in specification.submodule_search_locations:
            base = Path(location).joinpath(*submodules)
            for candidate in (base.with_suffix(".py"), base / "__init__.py"):
                if candidate.is_file():
                    return cls(path=candidate)
        return None


# %% the names


@dataclass(kw_only=True)
class SubclassNameFinder:
    """
    Finds the names modules bind to the subclasses of one class, which they define or
    import by absolute name, and remembers those of each module it had to read.
    """

    base_class: type
    """
    The class whose subclasses are looked for.
    """

    names_by_module: dict[str, frozenset[str]] = field(default_factory=dict)
    """
    The names found so far in each module imported from, by its absolute name.
    """

    def names_in(self, *, module: libcst.Module) -> frozenset[str]:
        """
        :return: The names *module* binds to a subclass of :attr:`base_class`.
        """
        names: set[str] = set()
        for statement in BodySyntax(body=module).statements:
            if isinstance(statement, libcst.ImportFrom):
                names |= self.imported_names(statement=statement)
            if isinstance(statement, libcst.ClassDef) and any(
                get_full_name_for_node(base.value) in {self.base_class.__name__, *names}
                for base in statement.bases
            ):
                names.add(statement.name.value)
        return frozenset(names)

    def imported_names(self, *, statement: libcst.ImportFrom) -> set[str]:
        """
        :return: The names *statement* binds to a subclass of :attr:`base_class`; none
            for a relative or star import.
        """
        if (
            statement.relative
            or statement.module is None
            or isinstance(statement.names, libcst.ImportStar)
        ):
            return set()
        exported = self.names_in_module(
            dotted_name=get_full_name_for_node(statement.module)
        )
        return {
            alias.evaluated_alias or alias.evaluated_name
            for alias in statement.names
            if alias.evaluated_name in exported
        }

    def names_in_module(self, *, dotted_name: str) -> frozenset[str]:
        """
        :param dotted_name: The absolute name of a module.
        :return: The names it binds to a subclass of :attr:`base_class`; none where its
            source is not importable here, or is still being read in an import cycle.
        """
        if dotted_name not in self.names_by_module:
            self.names_by_module[dotted_name] = frozenset()
            source_file = ImportableSourceFile.from_module_name(dotted_name=dotted_name)
            if source_file is not None:
                self.names_by_module[dotted_name] = self.names_in(
                    module=source_file.parse()
                )
        return self.names_by_module[dotted_name]
