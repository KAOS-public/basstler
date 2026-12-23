"""
The code of one file, body by body, with the names each expression in it sees.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property

from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.scopes import FunctionNode, ReadingContext, ScopeReader
from basstler.code_catalogue.source_module import SourceModule

COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
"""
The expressions binding names of their own by a loop.
"""


@dataclass(frozen=True)
class CodeBody:
    """
    The body of a module, class or function.
    """

    module: SourceModule
    """
    The file holding it.
    """

    statements: list[ast.stmt] = field(compare=False)
    """
    Its statements.
    """

    context: ReadingContext = field(default_factory=ReadingContext, compare=False)
    """
    The names seen in it.
    """

    function: FunctionNode | None = field(default=None, compare=False)
    """
    The function whose body it is, ``None`` for another body.
    """

    owner: DefinitionPlace | None = None
    """
    The class whose method it is, ``None`` for the body of anything else.
    """

    @property
    def name(self) -> str:
        """
        The qualified name of what it is the body of.
        """
        return self.context.path.qualified_name(self.module.path.name)

    @cached_property
    def own_nodes(self) -> tuple[ast.AST, ...]:
        """
        Every statement of it that is in no function or class it holds.
        """
        return self.module.scope_reader.own_statements(self.statements)

    # %%% the bodies in it

    @classmethod
    def all_in(cls, module: SourceModule) -> Iterator[CodeBody]:
        """
        :param module: A file.
        :return: Every body in it, its top level first.
        """
        pending = [cls(module, module.source.tree.body)]
        while pending:
            body = pending.pop()
            yield body
            pending.extend(body.inner_bodies)

    @property
    def inner_bodies(self) -> Iterator[CodeBody]:
        """
        The body of each function and class directly in it.
        """
        reader = self.module.scope_reader
        for node in self.own_nodes:
            if not isinstance(node, ast.ClassDef | FunctionNode):
                continue
            path = self.context.member_path(node.name)
            generic = self.context.with_scope(reader.type_parameter_scope(node, path))
            if isinstance(node, ast.ClassDef):
                yield CodeBody(
                    self.module,
                    node.body,
                    generic.body(path, reader.class_scope(node, path)),
                )
                continue
            yield CodeBody(
                self.module,
                node.body,
                generic.body(path, reader.function_scope(node, path)),
                node,
                DefinitionPlace(self.name, self.module.file)
                if self.context.kind == "class"
                else None,
            )

    # %%% the calls in it

    @property
    def calls(self) -> Iterator[tuple[ast.Call, frozenset[str]]]:
        """
        Each call evaluated in it, with the names a loop or a function within the
        expression binds around the call.
        """
        for node in self.own_nodes:
            for expression in self.expressions_of(node):
                yield from self.calls_in(expression, frozenset())

    @staticmethod
    def expressions_of(node: ast.AST) -> Iterator[ast.AST]:
        """
        :param node: A statement, exception handler or ``case``.
        :return: The parts of it evaluated where it stands, its annotations left out.
        """
        if isinstance(node, FunctionNode):
            yield from node.decorator_list
            yield from node.args.defaults
            yield from (default for default in node.args.kw_defaults if default)
            return
        if isinstance(node, ast.AnnAssign):
            yield from (part for part in (node.target, node.value) if part)
            return
        blocks = [id(part) for block in ScopeReader.blocks_of(node) for part in block]
        yield from (
            part for part in ast.iter_child_nodes(node) if id(part) not in blocks
        )

    @classmethod
    def calls_in(
        cls, expression: ast.AST, bound: frozenset[str]
    ) -> Iterator[tuple[ast.Call, frozenset[str]]]:
        """
        :param expression: An expression, or a part of a statement holding some.
        :param bound: The names bound within the whole expression around it.
        :return: As :attr:`calls`.
        """
        pending = [(expression, bound)]
        while pending:
            node, names = pending.pop()
            if isinstance(node, ast.Call):
                yield node, names
            names |= cls.names_bound_by(node)
            pending.extend((child, names) for child in ast.iter_child_nodes(node))

    @staticmethod
    def names_bound_by(node: ast.AST) -> frozenset[str]:
        """
        :param node: An expression.
        :return: The names it binds for the expressions in it alone.
        """
        if isinstance(node, ast.Lambda):
            return frozenset(
                parameter.arg
                for parameter in ast.walk(node.args)
                if isinstance(parameter, ast.arg)
            )
        if isinstance(node, COMPREHENSIONS):
            return frozenset(
                name.id
                for loop in node.generators
                for name in ast.walk(loop.target)
                if isinstance(name, ast.Name)
            )
        return frozenset()
