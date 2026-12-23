"""
Where each name in a statement is looked up: in the function, the class or the module
around it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
"""
An expression or statement whose body has names of its own.
"""

ComprehensionNode = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
"""
An expression whose loop variables are its own.
"""

DefinitionNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
"""
A statement defining a function or a class.
"""

# %% places


class NamePlace(StrEnum):
    """
    Whose name a name is.
    """

    FUNCTION = "function"
    """
    A parameter or variable of a function, lambda or comprehension.
    """

    CLASS = "class"
    """
    A name the class body around it binds.
    """

    MODULE = "module"
    """
    A name of the module, or a builtin.
    """


@dataclass(frozen=True)
class NameFrame:
    """
    The names one function, comprehension or class body binds.
    """

    names: frozenset[str]
    """
    The names.
    """

    global_names: frozenset[str] = frozenset()
    """
    The names it declares ``global``.
    """

    is_class: bool = False
    """
    Whether it is a class body, whose names the functions in it do not see.
    """


# %% the names a body binds


@dataclass
class BoundNames:
    """
    Collects the names a function or class body binds itself.
    """

    names: set[str] = field(default_factory=set)
    """
    The names bound.
    """

    global_names: set[str] = field(default_factory=set)
    """
    The names declared ``global``.
    """

    outer_names: set[str] = field(default_factory=set)
    """
    The names declared ``nonlocal``.
    """

    @classmethod
    def in_body(cls, body: Iterable[ast.AST], is_class: bool = False) -> NameFrame:
        """
        :param body: The parts of a function or class.
        :param is_class: Whether they are a class's.
        :return: The names they bind.
        """
        bound = cls()
        for node in body:
            bound.read(node)
        return NameFrame(
            frozenset(bound.names - bound.global_names - bound.outer_names),
            frozenset(bound.global_names),
            is_class,
        )

    def read(self, node: ast.AST) -> None:
        """
        Add the names a part binds, those within a function or class it holds aside.

        :param node: A part of a body.
        """
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                self.names.add(node.name)
                outer_parts = [
                    *node.decorator_list,
                    *(
                        [*node.bases, *node.keywords]
                        if isinstance(node, ast.ClassDef)
                        else NamePlaces.evaluated_outside(node.args)
                    ),
                ]
                for part in outer_parts:
                    self.read(part)
                return
            case ast.Lambda():
                return
            case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
                self.names |= {
                    inner.target.id
                    for inner in ast.walk(node)
                    if isinstance(inner, ast.NamedExpr)
                }
                return
            case ast.arg():
                self.names.add(node.arg)
            case ast.Global():
                self.global_names |= set(node.names)
            case ast.Nonlocal():
                self.outer_names |= set(node.names)
            case ast.Import() | ast.ImportFrom():
                self.names |= {
                    alias.asname or alias.name.partition(".")[0] for alias in node.names
                }
            case ast.Name(ctx=ast.Store() | ast.Del()):
                self.names.add(node.id)
            case ast.ExceptHandler(name=str()) | ast.MatchAs(name=str()):
                self.names.add(node.name)
            case ast.MatchStar(name=str()):
                self.names.add(node.name)
            case ast.MatchMapping(rest=str()):
                self.names.add(node.rest)
        for child in ast.iter_child_nodes(node):
            self.read(child)


# %% where names are looked up


@dataclass(frozen=True)
class NamePlaces:
    """
    Decides where every name in some statements is looked up.
    """

    places: dict[int, NamePlace] = field(default_factory=dict)
    """
    The place of each :class:`ast.Name`, by the node's identity.
    """

    @classmethod
    def of_statements(
        cls, statements: Iterable[ast.AST], frames: tuple[NameFrame, ...] = ()
    ) -> NamePlaces:
        """
        :param statements: Statements next to each other.
        :param frames: The functions and classes around them, outermost first.
        :return: The place of each name in them.
        """
        found = cls()
        for statement in statements:
            found.visit(statement, frames)
        return found

    @staticmethod
    def evaluated_outside(arguments: ast.arguments) -> list[ast.expr]:
        """
        :param arguments: A function's parameters.
        :return: Their defaults, which run where the function is defined.
        """
        return [
            default
            for default in (*arguments.defaults, *arguments.kw_defaults)
            if default is not None
        ]

    @staticmethod
    def annotations(node: FunctionNode) -> list[ast.expr]:
        """
        :param node: A function.
        :return: The annotations of its parameters and result.
        """
        arguments = node.args
        parameters = [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            *(
                extra
                for extra in (arguments.vararg, arguments.kwarg)
                if extra is not None
            ),
        ]
        found = [
            parameter.annotation
            for parameter in parameters
            if parameter.annotation is not None
        ]
        if not isinstance(node, ast.Lambda) and node.returns is not None:
            found.append(node.returns)
        return found

    @staticmethod
    def place_of(name: str, frames: tuple[NameFrame, ...]) -> NamePlace:
        """
        :param name: A name.
        :param frames: The functions and classes around where it is read, outermost
            first.
        :return: Whose name it is.
        """
        for depth, frame in enumerate(reversed(frames)):
            if name in frame.global_names:
                return NamePlace.MODULE
            if frame.is_class:
                if depth == 0 and name in frame.names:
                    return NamePlace.CLASS
                continue
            if name in frame.names:
                return NamePlace.FUNCTION
        return NamePlace.MODULE

    def visit(self, node: ast.AST, frames: tuple[NameFrame, ...]) -> None:
        """
        Record the place of each name in a part of the source.

        :param node: The part.
        :param frames: The functions and classes around it, outermost first.
        """
        match node:
            case ast.Name():
                self.places[id(node)] = self.place_of(node.id, frames)
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Lambda():
                self.visit_function(node, frames)
            case ast.ClassDef():
                self.visit_class(node, frames)
            case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
                self.visit_comprehension(node, frames)
            case _:
                for child in ast.iter_child_nodes(node):
                    self.visit(child, frames)

    def visit_each(
        self, nodes: Iterable[ast.AST], frames: tuple[NameFrame, ...]
    ) -> None:
        """
        :meth:`visit` several parts.

        :param nodes: The parts.
        :param frames: As :meth:`visit`.
        """
        for node in nodes:
            self.visit(node, frames)

    def visit_function(self, node: FunctionNode, frames: tuple[NameFrame, ...]) -> None:
        """
        :meth:`visit` a function: its defaults and decorators outside it, its body
        within.

        :param node: The function.
        :param frames: As :meth:`visit`.
        """
        body = [node.body] if isinstance(node, ast.Lambda) else node.body
        self.visit_each(self.evaluated_outside(node.args), frames)
        if not isinstance(node, ast.Lambda):
            self.visit_each(node.decorator_list, frames)
            frames = self.with_type_parameters(node, frames)
        self.visit_each(self.annotations(node), frames)
        parameters = [
            parameter
            for parameter in ast.walk(node.args)
            if isinstance(parameter, ast.arg)
        ]
        own = BoundNames.in_body(
            [*(ast.arg(parameter.arg) for parameter in parameters), *body]
        )
        self.visit_each(body, (*frames, own))

    def visit_class(self, node: ast.ClassDef, frames: tuple[NameFrame, ...]) -> None:
        """
        :meth:`visit` a class: its decorators and bases outside it, its body within.

        :param node: The class.
        :param frames: As :meth:`visit`.
        """
        self.visit_each(node.decorator_list, frames)
        frames = self.with_type_parameters(node, frames)
        self.visit_each([*node.bases, *node.keywords], frames)
        self.visit_each(node.body, (*frames, BoundNames.in_body(node.body, True)))

    def with_type_parameters(
        self, node: DefinitionNode, frames: tuple[NameFrame, ...]
    ) -> tuple[NameFrame, ...]:
        """
        :param node: A function or class.
        :param frames: As :meth:`visit`.
        :return: The frames with one of its type parameters, whose bounds are visited.
        """
        if not node.type_params:
            return frames
        inner = (
            *frames,
            NameFrame(frozenset(parameter.name for parameter in node.type_params)),
        )
        self.visit_each(node.type_params, inner)
        return inner

    def visit_comprehension(
        self, node: ComprehensionNode, frames: tuple[NameFrame, ...]
    ) -> None:
        """
        :meth:`visit` a comprehension: what it loops over first outside it, the rest
        within.

        :param node: The comprehension.
        :param frames: As :meth:`visit`.
        """
        first = node.generators[0]
        self.visit(first.iter, frames)
        inner = (
            *frames,
            NameFrame(
                frozenset(
                    name.id
                    for generator in node.generators
                    for name in ast.walk(generator.target)
                    if isinstance(name, ast.Name)
                )
            ),
        )
        self.visit_each([first.target, *first.ifs, *node.generators[1:]], inner)
        results = (
            [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
        )
        self.visit_each(results, inner)

    def is_module_name(self, node: ast.Name) -> bool:
        """
        :param node: A name visited.
        :return: Whether it is looked up in the module.
        """
        return self.places[id(node)] is NamePlace.MODULE


@dataclass(frozen=True)
class ModuleNames:
    """
    The names some statements look up in their module.
    """

    nodes: tuple[ast.Name, ...]
    """
    Each such name, wherever in the statements.
    """

    @classmethod
    def in_statements(
        cls, statements: tuple[ast.AST, ...], frames: tuple[NameFrame, ...] = ()
    ) -> ModuleNames:
        """
        :param statements: Statements next to each other.
        :param frames: As :meth:`NamePlaces.of_statements`.
        :return: The names they look up in the module.
        """
        places = NamePlaces.of_statements(statements, frames)
        return cls(tuple(cls.found(statements, places)))

    @staticmethod
    def found(
        statements: tuple[ast.AST, ...], places: NamePlaces
    ) -> Iterator[ast.Name]:
        """
        :param statements: Statements.
        :param places: The place of each name in them.
        :return: Those looked up in the module.
        """
        for statement in statements:
            for node in ast.walk(statement):
                if isinstance(node, ast.Name) and places.is_module_name(node):
                    yield node

    @property
    def names(self) -> frozenset[str]:
        """
        The names, each once.
        """
        return frozenset(node.id for node in self.nodes)
