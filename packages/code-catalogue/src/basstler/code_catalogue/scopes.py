"""
The names each part of a Python file binds, and what it binds them to.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property

from basstler.code_catalogue.python_source import (
    FUTURE_MODULE,
    LineSpan,
    ParsedSource,
    SourcePosition,
)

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

    PRIVATE_MARK = "__"
    """
    Starts a name Python puts the name of the class before, where a class body holds it.
    """

    @classmethod
    def is_private(cls, name: str) -> bool:
        """
        :param name: A name.
        :return: Whether Python changes it within a class.
        """
        return name.startswith(cls.PRIVATE_MARK) and not name.endswith(cls.PRIVATE_MARK)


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

    module_length: int = 0
    """
    How many of :attr:`parts` the statement names a module by; each part after them is
    read from the one before, as an attribute or else as a submodule.
    """

    def attribute(self, names: tuple[str, ...]) -> ImportPath:
        """
        :param names: Names read from what this path names, each from the one before.
        :return: The path of the last of them.
        """
        return replace(self, parts=(*self.parts, *names))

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

    written_path: str
    """
    The dotted path the statement names, which for ``import a.b`` is more than the
    package it binds.
    """

    lines: LineSpan
    """
    The lines naming it in its statement.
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

    end: SourcePosition = SourcePosition(0, 0)
    """
    Where the statement binding the name ends, the start of the file for a name bound
    before any of its code runs; it tells two definitions of one name apart.
    """


@dataclass(frozen=True)
class FunctionBinding(DefinitionBinding):
    """
    A function, whose overloads count as one definition with it.
    """


@dataclass(frozen=True)
class ValueBinding(DefinitionBinding):
    """
    A value a module assigns.
    """

    value: ast.expr | None = None
    """
    What the one name is assigned, ``None`` when it is only annotated or assigned with
    others.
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

    conditional_names: frozenset[str] = frozenset()
    """
    The names a module binds in a block, such as an ``if`` or a ``try``, that may not
    run.
    """

    names_above_wildcard: frozenset[str] = frozenset()
    """
    The names a module binds above an ``import *``, which may bind them again.
    """

    global_names: frozenset[str] = frozenset()
    """
    The names a class or function binds in the module, by ``global``.
    """

    @classmethod
    def from_bindings(
        cls,
        kind: ScopeKind,
        bindings: Iterable[tuple[str, NameBinding]],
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


# %% where a definition is read


class NameUse(StrEnum):
    """
    When what a name stands for is looked up.
    """

    IMMEDIATE = "immediate"
    """
    Where it is written, as in a decorator or a base class.
    """

    ANNOTATION = "annotation"
    """
    Where it is written or once the file is read, which depends on Python's version.
    """

    DEFERRED = "deferred"
    """
    Once the file is read, as in an annotation kept as text.
    """


@dataclass(frozen=True)
class NameReading:
    """
    The place one name is read at, while the code around it still binds names.
    """

    position: SourcePosition
    """
    Where the name is.
    """

    use: NameUse
    """
    When it is looked up.
    """

    finished_scopes: int = 0
    """
    How many of the scopes seen there, the outermost first, have bound all their names,
    as those around a function have when its body runs.
    """

    def precedes(self, binding: NameBinding) -> bool:
        """
        :param binding: What a scope whose code still runs binds the name to.
        :return: Whether the name is read before that is bound.
        """
        return (
            self.use is not NameUse.DEFERRED
            and isinstance(binding, DefinitionBinding)
            and self.position < binding.end
        )


@dataclass(frozen=True)
class ReadingContext:
    """
    The place in a file whose names are read.
    """

    path: LocalPath = LocalPath()
    """
    The definition whose body it is, the module's for the top level.
    """

    scopes: tuple[Scope, ...] = ()
    """
    The scopes whose names are seen there, innermost first, without the top level.
    """

    kind: ScopeKind = ScopeKind.MODULE
    """
    Whose body it is.
    """

    finished_scopes: int = 0
    """
    As :attr:`NameReading.finished_scopes`, the file's top level among them.
    """

    use: NameUse = NameUse.IMMEDIATE
    """
    When the names read there are looked up.
    """

    def reading_at(self, expression: ast.expr) -> NameReading:
        """
        :param expression: An expression there.
        :return: The place it reads its first name at.
        """
        return NameReading(
            SourcePosition.start_of(expression), self.use, self.finished_scopes
        )

    def member_path(self, name: str) -> LocalPath:
        """
        :param name: The name of a definition in the body.
        :return: Its path, that of a module's own when the body declares it ``global``.
        """
        if self.scopes and name in self.scopes[0].global_names:
            return LocalPath().member(name)
        if self.kind is ScopeKind.FUNCTION:
            return self.path.inside_function.member(name)
        return self.path.member(name)

    def with_scope(self, scope: Scope) -> ReadingContext:
        """
        :param scope: A scope around less than the whole body.
        :return: This place, seeing the names of that scope first.
        """
        return replace(self, scopes=(scope, *self.scopes))

    def body(self, path: LocalPath, scope: Scope) -> ReadingContext:
        """
        :param path: A definition read in this place.
        :param scope: The names its body binds.
        :return: Its body, which sees no name of a class around it.
        """
        around = tuple(seen for seen in self.scopes if seen.kind is not ScopeKind.CLASS)
        return ReadingContext(
            path,
            (scope, *around),
            scope.kind,
            len(around) + 1
            if scope.kind is ScopeKind.FUNCTION
            else self.finished_scopes,
        )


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

    statements_by_body: dict[int, tuple[ast.AST, ...]] = field(
        default_factory=dict, compare=False, repr=False
    )
    """
    :meth:`own_statements` of each body asked for so far, by the identity of its list,
    which the source's tree keeps.
    """

    @cached_property
    def every_statement(self) -> tuple[ast.AST, ...]:
        """
        Every statement of the file, at any depth.
        """
        return tuple(self.statements_in(self.source.tree.body, enters_definitions=True))

    @cached_property
    def imported_names(self) -> tuple[ImportedName, ...]:
        """
        What the file's imports bind, wherever they are.
        """
        return tuple(
            name
            for node in self.every_statement
            for name in self.names_imported_by(node)
        )

    def module_scope(self) -> Scope:
        """
        :return: The names the file's top level binds, those a function declares
            ``global`` included as values without a record.
        """
        rebound = (
            (name, UnrecordedBinding())
            for node in self.every_statement
            if isinstance(node, ast.Global)
            for name in node.names
        )
        scope = Scope.from_bindings(
            ScopeKind.MODULE,
            (
                *self.bindings_in(self.source.tree.body, LocalPath(), is_module=True),
                *rebound,
            ),
        )
        return replace(
            scope,
            conditional_names=frozenset(
                name
                for statement in self.source.tree.body
                if not isinstance(statement, DefinitionNode)
                for block in self.blocks_of(statement)
                for name, _ in self.bindings_in(block, LocalPath(), is_module=True)
            ),
            names_above_wildcard=(
                self.names_above_wildcard(scope)
                if scope.has_wildcard_import
                else frozenset()
            ),
        )

    def names_above_wildcard(self, scope: Scope) -> frozenset[str]:
        """
        :param scope: The names the file's top level binds, an ``import *`` among them.
        :return: Those bound above the last ``import *``.
        """
        statements = self.own_statements(self.source.tree.body)
        wildcard = max(
            SourcePosition.end_of(node)
            for node in statements
            for imported in self.names_imported_by(node)
            if imported.bound_name == WILDCARD
        )
        imported_above = {
            imported.bound_name
            for node in statements
            for imported in self.names_imported_by(node)
            if SourcePosition.end_of(node) < wildcard
        }
        return frozenset(imported_above - {WILDCARD}) | {
            name
            for name, bindings in scope.bindings.items()
            for binding in bindings
            if isinstance(binding, DefinitionBinding) and binding.end < wildcard
        }

    def class_scope(self, node: ast.ClassDef, path: LocalPath) -> Scope:
        """
        :param node: A class definition.
        :param path: Where it is.
        :return: The names its body binds.
        """
        return self.scope_within(
            ScopeKind.CLASS, node, self.bindings_in(node.body, path)
        )

    def function_scope(self, node: FunctionNode, path: LocalPath) -> Scope:
        """
        :param node: A function definition.
        :param path: Where it is.
        :return: The names its parameters and its body bind.
        """
        parameters = tuple(
            (parameter.arg, UnrecordedBinding())
            for parameter in ast.walk(node.args)
            if isinstance(parameter, ast.arg)
        )
        scope = self.scope_within(
            ScopeKind.FUNCTION,
            node,
            (*parameters, *self.bindings_in(node.body, path.inside_function)),
        )
        if ast.Nonlocal not in self.declarations:
            return scope
        bound_within = self.names_declared(
            ast.Nonlocal, self.statements_in(node.body, enters_definitions=True)
        )
        return replace(
            scope,
            bindings={
                name: (
                    bindings | {UnrecordedBinding()}
                    if name in bound_within
                    else bindings
                )
                for name, bindings in scope.bindings.items()
            },
        )

    def scope_within(
        self,
        kind: ScopeKind,
        node: DefinitionNode,
        bindings: Iterable[tuple[str, NameBinding]],
    ) -> Scope:
        """
        :param kind: Whether *node* is a class or a function.
        :param node: The class or function.
        :param bindings: Each name its body binds, with what it is bound to.
        :return: Its scope, without the names it binds in a scope around it.
        """
        if not self.declarations:
            return Scope.from_bindings(kind, bindings)
        own = self.own_statements(node.body)
        global_names = self.names_declared(ast.Global, own)
        elsewhere = global_names | self.names_declared(ast.Nonlocal, own)
        return replace(
            Scope.from_bindings(
                kind, ((name, one) for name, one in bindings if name not in elsewhere)
            ),
            global_names=global_names,
        )

    @cached_property
    def declarations(self) -> frozenset[type[ast.Global | ast.Nonlocal]]:
        """
        Which of ``global`` and ``nonlocal`` the file has.
        """
        return frozenset(
            type(node)
            for node in self.every_statement
            if isinstance(node, (ast.Global, ast.Nonlocal))
        )

    @staticmethod
    def names_declared(
        kind: type[ast.Global | ast.Nonlocal], statements: Iterable[ast.AST]
    ) -> frozenset[str]:
        """
        :param kind: ``global`` or ``nonlocal``.
        :param statements: Statements.
        :return: The names they declare so.
        """
        return frozenset(
            name for node in statements if isinstance(node, kind) for name in node.names
        )

    @staticmethod
    def type_parameter_scope(
        node: DefinitionNode | ast.TypeAlias, path: LocalPath
    ) -> Scope:
        """
        :param node: A function or class definition, or a type alias.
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
        declared: dict[str, ValueBinding] = {}
        assigned: set[str] = set()
        for node in self.own_statements(statements):
            if isinstance(node, ast.ClassDef):
                yield (
                    node.name,
                    DefinitionBinding(
                        path.member(node.name), SourcePosition.end_of(node)
                    ),
                )
            elif isinstance(node, FunctionNode) and not self.is_overload(node):
                yield (
                    node.name,
                    FunctionBinding(
                        path.member(node.name), SourcePosition.end_of(node)
                    ),
                )
            for imported in self.names_imported_by(node):
                yield imported.bound_name, ImportedBinding(imported.path)
            if not (is_module and isinstance(node, AssignmentNode)):
                continue
            for name in self.assigned_names(node):
                binding = ValueBinding(
                    path.member(name.id),
                    SourcePosition.end_of(node),
                    node.value if self.assigns_one_name(node) else None,
                )
                if isinstance(node, ast.AnnAssign) and node.value is None:
                    declared.setdefault(name.id, binding)
                    continue
                assigned.add(name.id)
                yield name.id, binding
        for name, binding in declared.items():
            if name not in assigned:
                yield name, binding
        for name in self.names_stored_in(statements, not is_module):
            yield name, UnrecordedBinding()

    @staticmethod
    def is_overload(node: FunctionNode) -> bool:
        """
        :param node: A function definition.
        :return: Whether it only declares a signature of the function defined after it.
        """
        return any(
            ParsedSource.referenced_name(decorator) == OVERLOAD
            for decorator in node.decorator_list
        )

    @staticmethod
    def assigns_one_name(node: AssignmentNode) -> bool:
        """
        :param node: An assignment.
        :return: Whether its value is what one plain name is bound to.
        """
        if isinstance(node, ast.Assign):
            return len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        return isinstance(node, (ast.AnnAssign, ast.TypeAlias))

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
                    ImportPath(path if alias.asname else path[:1], module_length=1),
                    alias.name,
                    LineSpan(alias.lineno, alias.end_lineno),
                )
        if isinstance(node, ast.ImportFrom) and node.module != FUTURE_MODULE:
            module = tuple(
                node.module.split(QualifiedNamePart.SEPARATOR) if node.module else ()
            )
            for alias in node.names:
                path = ImportPath(
                    module if alias.name == WILDCARD else (*module, alias.name),
                    node.level,
                    len(module),
                )
                yield ImportedName(
                    alias.asname or alias.name,
                    path,
                    str(path),
                    LineSpan(alias.lineno, alias.end_lineno),
                )

    def own_statements(self, statements: list[ast.stmt]) -> tuple[ast.AST, ...]:
        """
        :param statements: The body of a module, class or function of the file.
        :return: Every statement, exception handler and ``case`` in it that is in no
            function or class it holds, those definitions themselves included, in order.
        """
        key = id(statements)
        if key not in self.statements_by_body:
            self.statements_by_body[key] = tuple(
                self.statements_in(statements, enters_definitions=False)
            )
        return self.statements_by_body[key]

    @staticmethod
    def statements_in(
        statements: list[ast.stmt], enters_definitions: bool
    ) -> Iterator[ast.AST]:
        """
        :param statements: A body.
        :param enters_definitions: Whether the bodies of the functions and classes in it
            are read too.
        :return: Its statements, exception handlers and ``case`` blocks, in order.
        """
        pending: list[ast.AST] = list(reversed(statements))
        while pending:
            node = pending.pop()
            yield node
            if not enters_definitions and isinstance(node, DefinitionNode):
                continue
            for block in reversed(ScopeReader.blocks_of(node)):
                pending.extend(reversed(block))

    @staticmethod
    def blocks_of(node: ast.AST) -> list[list[ast.AST]]:
        """
        :param node: A statement, exception handler or ``case``.
        :return: Each block of statements, handlers or cases it holds directly.
        """
        return [
            value
            for value in vars(node).values()
            if isinstance(value, list) and value and isinstance(value[0], BLOCK_PARTS)
        ]

    def names_stored_in(
        self, statements: list[ast.stmt], counts_assignments: bool
    ) -> set[str]:
        """
        :param statements: The body of a module, class or function.
        :param counts_assignments: Whether the names its assignments bind are among
            them.
        :return: The names a statement other than a definition or an import binds in it,
            in an assignment, a loop, a ``with``, a handler, a pattern or a walrus.
        """
        names: set[str] = set()
        for node in self.own_statements(statements):
            if isinstance(node, DefinitionNode) or (
                isinstance(node, AssignmentNode) and not counts_assignments
            ):
                continue
            if isinstance(node, ast.ExceptHandler) and node.name:
                names.add(node.name)
            if isinstance(node, ast.match_case):
                names |= self.names_captured_by(node.pattern)
            for target in self.binding_expressions(node):
                if isinstance(target, ast.Name):
                    names.add(target.id)
                    continue
                names |= {
                    name.id
                    for name in ast.walk(target)
                    if isinstance(name, ast.Name) and not isinstance(name.ctx, ast.Load)
                }
        if WALRUS in self.source.text:
            names |= {
                node.target.id
                for statement in statements
                if not isinstance(statement, DefinitionNode)
                for node in ast.walk(statement)
                if isinstance(node, ast.NamedExpr)
            }
        return names

    def names_always_bound(self, statements: list[ast.stmt]) -> frozenset[str]:
        """
        :param statements: The body of a class, or a block of it.
        :return: The names a definition, an import or an assignment in it has bound
            whenever its end is reached.
        """
        bound: frozenset[str] = frozenset()
        for node in statements:
            if isinstance(node, ast.If):
                bound |= self.names_always_bound(node.body) & self.names_always_bound(
                    node.orelse
                )
            elif isinstance(node, (ast.Try, ast.TryStar)):
                ends = [
                    self.names_always_bound([*node.body, *node.orelse]),
                    *(self.names_always_bound(one.body) for one in node.handlers),
                ]
                bound |= frozenset.intersection(*ends)
                bound |= self.names_always_bound(node.finalbody)
            elif isinstance(node, DefinitionNode):
                bound |= {node.name}
            elif isinstance(node, ast.AnnAssign) and node.value is None:
                continue
            elif isinstance(node, AssignmentNode):
                bound |= {name.id for name in self.assigned_names(node)}
            else:
                bound |= {one.bound_name for one in self.names_imported_by(node)}
            bound -= self.names_deleted_in(node)
        return bound

    @staticmethod
    def names_deleted_in(statement: ast.stmt) -> set[str]:
        """
        :param statement: A statement.
        :return: The names it or a block of it deletes.
        """
        if isinstance(statement, DefinitionNode):
            return set()
        return {
            name.id
            for name in ast.walk(statement)
            if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Del)
        }

    @staticmethod
    def binding_expressions(node: ast.AST) -> list[ast.expr]:
        """
        :param node: A statement.
        :return: The expressions it assigns to or deletes.
        """
        if isinstance(node, (ast.Assign, ast.Delete)):
            return node.targets
        if isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor)):
            return [node.target]
        if isinstance(node, ast.TypeAlias):
            return [node.name]
        if isinstance(node, (ast.With, ast.AsyncWith)):
            return [item.optional_vars for item in node.items if item.optional_vars]
        return []

    @staticmethod
    def names_captured_by(pattern: ast.pattern) -> set[str]:
        """
        :param pattern: The pattern of a ``case``.
        :return: The names it binds.
        """
        names = {
            node.rest if isinstance(node, ast.MatchMapping) else node.name
            for node in ast.walk(pattern)
            if isinstance(node, (ast.MatchAs, ast.MatchStar, ast.MatchMapping))
        }
        return {name for name in names if name is not None}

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


BLOCK_PARTS = (ast.stmt, ast.ExceptHandler, ast.match_case)
"""
What a block of a statement is a list of.
"""

OVERLOAD = "overload"
"""
The decorator of :mod:`typing` declaring one signature of a function.
"""

WALRUS = ":="
"""
The operator assigning a name within an expression.
"""

AssignmentNode = ast.Assign | ast.AnnAssign | ast.AugAssign | ast.TypeAlias
"""
A statement assigning names.
"""
