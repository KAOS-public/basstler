"""
What a Python file declares for others, and what it uses of what is declared somewhere.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from basstler.python_module import SEPARATOR

# %% one use


class UseKind(StrEnum):
    """
    What a use names, in the words a reader is told it with.
    """

    MODULE_NAME = "name"
    """
    A name a module binds, imported from it or read inside it.
    """

    MEMBER = "member"
    """
    An attribute of a class, or a parameter of a class or function.
    """

    ATTRIBUTE = "attribute"
    """
    An attribute of something whose class the file does not say.
    """

    FIXTURE = "test fixture"
    """
    A fixture a test takes.
    """

    FILE = "file"
    """
    A file, by its name.
    """


@dataclass(frozen=True, kw_only=True)
class Use:
    """
    One thing used or declared, told apart by its kind, owner and name.
    """

    kind: UseKind
    """
    What it is.
    """

    identifier: str
    """
    Its own name.
    """

    owner: str = ""
    """
    The dotted module or the class or function it belongs to; empty where none is known.
    """

    def __str__(self) -> str:
        """
        :return: The use as a reader is told it.
        """
        owned = f"{self.owner}.{self.identifier}" if self.owner else self.identifier
        return f"{self.kind} {owned}"


# %% one file


@dataclass(frozen=True, kw_only=True)
class PythonUses:
    """
    What the source of one module declares and uses.
    """

    text: str
    """
    The source.
    """

    module_name: str
    """
    The module's dotted name.
    """

    @cached_property
    def nodes(self) -> tuple[ast.AST, ...]:
        """
        Every node of the source's syntax tree.

        :raises SyntaxError: If the source is not valid Python.
        """
        return tuple(ast.walk(ast.parse(self.text)))

    @cached_property
    def classes(self) -> tuple[ast.ClassDef, ...]:
        """
        The classes it defines, at whatever depth.
        """
        return tuple(node for node in self.nodes if isinstance(node, ast.ClassDef))

    @cached_property
    def functions(self) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]:
        """
        The functions and methods it defines, at whatever depth.
        """
        return tuple(
            node
            for node in self.nodes
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        )

    @cached_property
    def base_names(self) -> dict[str, frozenset[str]]:
        """
        The names of the base classes of each class it defines.
        """
        return {
            defined.name: frozenset(
                name
                for base in defined.bases
                if (name := self.last_name(node=base)) is not None
            )
            for defined in self.classes
        }

    # %% declared

    @cached_property
    def declared(self) -> frozenset[Use]:
        """
        What it declares.
        """
        bound = {name for node in self.nodes for name in self.names_bound_by(node=node)}
        members = {
            (defined.name, name)
            for defined in self.classes
            for name in self.members_of(defined=defined)
        } | {
            (function.name, name)
            for function in self.functions
            for name in self.parameter_names_of(function=function)
        }
        return frozenset(
            [
                *(self.own_name(name=name) for name in bound),
                *(
                    Use(kind=UseKind.MEMBER, owner=owner, identifier=name)
                    for owner, name in members
                ),
                *(
                    Use(kind=UseKind.ATTRIBUTE, identifier=name)
                    for name in {name for _, name in members} | bound
                ),
                *(
                    Use(kind=UseKind.FIXTURE, identifier=function.name)
                    for function in self.functions
                    if self.is_fixture(function=function)
                ),
            ]
        )

    def own_name(self, *, name: str) -> Use:
        """
        :param name: A name read or bound in the module.
        :return: It as the module's.
        """
        return Use(
            kind=UseKind.MODULE_NAME, owner=self.module_name, identifier=name
        )

    @staticmethod
    def names_bound_by(*, node: ast.AST) -> tuple[str, ...]:
        """
        :param node: A node of the source.
        :return: The names it binds.
        """
        match node:
            case (
                ast.ClassDef(name=name)
                | ast.FunctionDef(name=name)
                | ast.AsyncFunctionDef(name=name)
                | ast.Name(id=name, ctx=ast.Store())
                | ast.arg(arg=name)
                | ast.MatchAs(name=str(name))
                | ast.MatchStar(name=str(name))
                | ast.TypeVar(name=name)
            ):
                return (name,)
            case ast.Import(names=aliases) | ast.ImportFrom(names=aliases):
                return tuple(
                    alias.asname or alias.name.partition(".")[0] for alias in aliases
                )
        return ()

    @staticmethod
    def members_of(*, defined: ast.ClassDef) -> frozenset[str]:
        """
        :param defined: A class.
        :return: The names its body binds and those its methods assign on an instance.
        """
        return frozenset(
            name
            for statement in defined.body
            for node in (
                statement,
                *(ast.walk(statement) if isinstance(statement, ast.Assign) else ()),
                *((statement.target,) if isinstance(statement, ast.AnnAssign) else ()),
            )
            for name in PythonUses.names_bound_by(node=node)
        ) | {
            node.attr
            for node in ast.walk(defined)
            if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
        }

    @staticmethod
    def parameter_names_of(
        *, function: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> tuple[str, ...]:
        """
        :param function: A function.
        :return: The parameters it can be given by name.
        """
        arguments = function.args
        return tuple(
            argument.arg for argument in (*arguments.args, *arguments.kwonlyargs)
        )

    @staticmethod
    def is_fixture(*, function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """
        :param function: A function.
        :return: Whether pytest hands it to the tests naming it.
        """
        return any(
            PythonUses.last_name(
                node=decorator.func if isinstance(decorator, ast.Call) else decorator
            )
            == "fixture"
            for decorator in function.decorator_list
        )

    # %% used

    @cached_property
    def used(self) -> frozenset[Use]:
        """
        What it uses.
        """
        return frozenset(use for node in self.nodes for use in self.uses_of(node=node))

    def uses_of(self, *, node: ast.AST) -> tuple[Use, ...]:
        """
        :param node: A node of the source.
        :return: What the node itself uses, not what its parts do.
        """
        match node:
            case ast.Import(names=aliases):
                return tuple(
                    Use(kind=UseKind.MODULE_NAME, owner=package, identifier=module)
                    for alias in aliases
                    for package, _, module in (alias.name.rpartition("."),)
                )
            case ast.ImportFrom(names=aliases):
                return tuple(
                    Use(
                        kind=UseKind.MODULE_NAME,
                        owner=self.imported_module_name(statement=node),
                        identifier=alias.name,
                    )
                    for alias in aliases
                )
            case ast.Name(id=name, ctx=ast.Load()):
                return (self.own_name(name=name),)
            case ast.Attribute(value=value, attr=name, ctx=ast.Load()):
                bare = Use(kind=UseKind.ATTRIBUTE, identifier=name)
                if not isinstance(value, ast.Name):
                    return (bare,)
                return (
                    bare,
                    Use(kind=UseKind.MEMBER, owner=value.id, identifier=name),
                )
            case ast.Call(func=function, keywords=keywords):
                called = self.last_name(node=function)
                return tuple(
                    Use(
                        kind=UseKind.MEMBER, owner=called, identifier=keyword.arg
                    )
                    for keyword in keywords
                    if keyword.arg is not None and called is not None
                )
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                if not (
                    node.name.startswith("test_") or self.is_fixture(function=node)
                ):
                    return ()
                return tuple(
                    Use(kind=UseKind.FIXTURE, identifier=name)
                    for name in self.parameter_names_of(function=node)
                )
        return ()

    def imported_module_name(self, *, statement: ast.ImportFrom) -> str:
        """
        :param statement: An import of names from a module.
        :return: The module's dotted name from its root, also when the import is
            relative.
        """
        if not statement.level:
            return statement.module
        around = self.module_name.split(SEPARATOR)[: -statement.level]
        return SEPARATOR.join((*around, *filter(None, (statement.module,))))

    @staticmethod
    def last_name(*, node: ast.expr) -> str | None:
        """
        :param node: An expression that may name a class or function.
        :return: The last part of its name, ``None`` when it is no name.
        """
        match node:
            case ast.Name(id=name) | ast.Attribute(attr=name):
                return name
            case ast.Subscript(value=value):
                return PythonUses.last_name(node=value)
        return None
