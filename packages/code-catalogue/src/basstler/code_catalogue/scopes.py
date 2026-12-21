"""
The names each part of a Python file binds, and what it binds them to.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from basstler.code_catalogue.python_source import FUTURE_MODULE, ParsedSource

# %% dotted names


class QualifiedNamePart(StrEnum):
    """
    The parts of a qualified name that no source spells.
    """

    SEPARATOR = "."
    """
    Stands between a definition's name and its owner's.
    """

    LOCAL_NAMES = "<locals>"
    """
    Stands between a function's name and what is defined in it.
    """


@dataclass(frozen=True)
class LocalPath:
    """
    Where a definition is within its module, as Python spells ``__qualname__``.
    """

    parts: tuple[str, ...] = ()
    """
    The names of the definitions holding it, outermost first, then its own; none for
    the module itself.
    """

    def member(self, name: str) -> LocalPath:
        """
        :param name: The name of something a class or the module defines.
        :return: Its path.
        """
        return LocalPath((*self.parts, name))

    @property
    def inside_function(self) -> LocalPath:
        """
        The path every definition in the body of the function at this path starts with.
        """
        return self.member(QualifiedNamePart.LOCAL_NAMES)

    def qualified_name(self, module: str) -> str:
        """
        :param module: The dotted path of the module holding it.
        :return: Its qualified name.
        """
        return QualifiedNamePart.SEPARATOR.join((module, *self.parts))


@dataclass(frozen=True)
class ImportPath:
    """
    What an import statement names: a module, or a member of one.
    """

    parts: tuple[str, ...]
    """
    The dotted path, split at its dots, without the dots a relative one starts with.
    """

    level: int = 0
    """
    How many dots it starts with; none for an absolute path.
    """

    def attribute(self, names: tuple[str, ...]) -> ImportPath:
        """
        :param names: Names read from what this path names, each from the one before.
        :return: The path of the last of them.
        """
        return ImportPath((*self.parts, *names), self.level)

    def __str__(self) -> str:
        """
        :return: The path as written, its leading dots included.
        """
        return QualifiedNamePart.SEPARATOR * self.level + (
            QualifiedNamePart.SEPARATOR.join(self.parts)
        )


@dataclass(frozen=True)
class ImportedName:
    """
    A name an import statement binds.
    """

    bound_name: str
    """
    The name the rest of the file refers to; :data:`WILDCARD` for an ``import *``.
    """

    path: ImportPath
    """
    What it is bound to; the module read by an ``import *``.
    """


# %% what a name is bound to


@dataclass(frozen=True)
class NameBinding:
    """
    Something a scope binds a name to.
    """


@dataclass(frozen=True)
class DefinitionBinding(NameBinding):
    """
    A definition the catalogue holds, in the same file.
    """

    path: LocalPath
    """
    Where the definition is.
    """


@dataclass(frozen=True)
class ImportedBinding(NameBinding):
    """
    A module, or a member of one.
    """

    path: ImportPath
    """
    What the import names.
    """


@dataclass(frozen=True)
class UnrecordedBinding(NameBinding):
    """
    A value the catalogue holds no definition of.
    """


# %% one scope


class ScopeKind(StrEnum):
    """
    Whose names a scope holds.
    """

    MODULE = "module"
    """
    A file's top level.
    """

    CLASS = "class"
    """
    A class body, whose names the functions in it do not see.
    """

    FUNCTION = "function"
    """
    A function's body.
    """

    TYPE_PARAMETERS = "type parameters"
    """
    The square brackets after a class's or function's name.
    """


@dataclass(frozen=True)
class Scope:
    """
    The names one part of a file binds.
    """

    kind: ScopeKind
    """
    Whose names they are.
    """

    bindings: Mapping[str, frozenset[NameBinding]] = field(default_factory=dict)
    """
    Everything each name is bound to, wherever in the scope.
    """

    has_wildcard_import: bool = False
    """
    Whether an ``import *`` may bind further names.
    """

    @classmethod
    def from_bindings(
        cls, kind: ScopeKind, bindings: Iterable[tuple[str, NameBinding]]
    ) -> Scope:
        """
        :param kind: Whose names they are.
        :param bindings: Each name bound, with what it is bound to.
        :return: The scope of those names.
        """
        collected: dict[str, set[NameBinding]] = {}
        for name, binding in bindings:
            collected.setdefault(name, set()).add(binding)
        return cls(
            kind,
            {name: frozenset(bound) for name, bound in collected.items()},
            WILDCARD in collected,
        )


WILDCARD = "*"
"""
The name an ``import *`` lists.
"""


DefinitionNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
"""
A statement defining a function or a class.
"""

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A statement defining a function.
"""


# %% reading scopes


@dataclass(frozen=True)
class ScopeReader:
    """
    Reads the names each scope of one file binds.
    """

    source: ParsedSource
    """
    The file read.
    """

    def module_scope(self) -> Scope:
        """
        :return: The names the file's top level binds, those a function declares
            ``global`` included as values without a record.
        """
        rebound = (
            (name, UnrecordedBinding())
            for node in ast.walk(self.source.tree)
            if isinstance(node, ast.Global)
            for name in node.names
        )
        return Scope.from_bindings(
            ScopeKind.MODULE,
            (
                *self.bindings_in(self.source.tree.body, LocalPath(), is_module=True),
                *rebound,
            ),
        )

    def class_scope(self, node: ast.ClassDef, path: LocalPath) -> Scope:
        """
        :param node: A class definition.
        :param path: Where it is.
        :return: The names its body binds.
        """
        return Scope.from_bindings(ScopeKind.CLASS, self.bindings_in(node.body, path))

    def function_scope(self, node: FunctionNode, path: LocalPath) -> Scope:
        """
        :param node: A function definition.
        :param path: Where it is.
        :return: The names its parameters and its body bind.
        """
        parameters = (
            (parameter.arg, UnrecordedBinding())
            for parameter in ast.walk(node.args)
            if isinstance(parameter, ast.arg)
        )
        return Scope.from_bindings(
            ScopeKind.FUNCTION,
            (*parameters, *self.bindings_in(node.body, path.inside_function)),
        )

    @staticmethod
    def type_parameter_scope(node: DefinitionNode, path: LocalPath) -> Scope:
        """
        :param node: A function or class definition.
        :param path: Where it is.
        :return: The type parameters it declares.
        """
        return Scope.from_bindings(
            ScopeKind.TYPE_PARAMETERS,
            (
                (parameter.name, DefinitionBinding(path.member(parameter.name)))
                for parameter in node.type_params
            ),
        )

    def bindings_in(
        self, statements: list[ast.stmt], path: LocalPath, is_module: bool = False
    ) -> Iterator[tuple[str, NameBinding]]:
        """
        :param statements: The body of a module, class or function.
        :param path: What the path of a definition in it starts with.
        :param is_module: Whether its assignments are definitions of their own.
        :return: Each name it binds, with what it binds it to.
        """
        for node in self.own_nodes(statements):
            if isinstance(node, DefinitionNode):
                yield node.name, DefinitionBinding(path.member(node.name))
            for imported in self.names_imported_by(node):
                yield imported.bound_name, ImportedBinding(imported.path)
        assigned = (
            {
                target.id
                for node in self.own_nodes(statements)
                if isinstance(node, AssignmentNode)
                for target in self.assigned_names(node)
            }
            if is_module
            else frozenset()
        )
        for name in assigned:
            yield name, DefinitionBinding(path.member(name))
        for name in self.names_stored_in(statements) - assigned:
            yield name, UnrecordedBinding()

    @staticmethod
    def names_imported_by(node: ast.AST) -> Iterator[ImportedName]:
        """
        :param node: A node of the file.
        :return: The names it binds as an import statement, none for any other node.
        """
        if isinstance(node, ast.Import):
            for alias in node.names:
                path = tuple(alias.name.split(QualifiedNamePart.SEPARATOR))
                yield ImportedName(
                    alias.asname or path[0],
                    ImportPath(path if alias.asname else path[:1]),
                )
        if isinstance(node, ast.ImportFrom) and node.module != FUTURE_MODULE:
            module = tuple(
                node.module.split(QualifiedNamePart.SEPARATOR) if node.module else ()
            )
            for alias in node.names:
                yield ImportedName(
                    alias.asname or alias.name,
                    ImportPath(
                        module if alias.name == WILDCARD else (*module, alias.name),
                        node.level,
                    ),
                )

    @staticmethod
    def own_nodes(statements: list[ast.stmt]) -> Iterator[ast.AST]:
        """
        :param statements: The body of a module, class or function.
        :return: Every node in it that is in no function, class, lambda or
            comprehension it holds, those definitions themselves included, in order.
        """
        pending: list[ast.AST] = list(reversed(statements))
        while pending:
            node = pending.pop()
            yield node
            if not isinstance(node, (DefinitionNode, ast.Lambda, *COMPREHENSIONS)):
                pending.extend(reversed(list(ast.iter_child_nodes(node))))

    @staticmethod
    def names_stored_in(statements: list[ast.stmt]) -> set[str]:
        """
        :param statements: The body of a module, class or function.
        :return: The names a statement other than a definition or an import binds in it,
            in an assignment, a loop, a ``with``, a handler, a pattern or a walrus.
        """
        names = {
            target.target.id
            for statement in statements
            if not isinstance(statement, DefinitionNode)
            for target in ast.walk(statement)
            if isinstance(target, ast.NamedExpr)
        }
        for node in ScopeReader.own_nodes(statements):
            if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
                names.add(node.id)
            elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
                names.add(node.name or "")
            elif isinstance(node, ast.MatchMapping):
                names.add(node.rest or "")
        return names - {""}

    @staticmethod
    def assigned_names(node: AssignmentNode) -> tuple[ast.Name, ...]:
        """
        :param node: An assignment.
        :return: The names it assigns, those within a tuple included.
        """
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.name]
            if isinstance(node, ast.TypeAlias)
            else [node.target]
        )
        return tuple(
            name
            for target in targets
            for name in ast.walk(target)
            if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)
        )


COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
"""
The expressions whose loop variables are theirs alone.
"""

AssignmentNode = ast.Assign | ast.AnnAssign | ast.AugAssign | ast.TypeAlias
"""
A statement assigning names.
"""
