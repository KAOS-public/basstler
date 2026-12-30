"""
Decorators returning a wrapper that passes its arguments on to what they decorate.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import StrEnum
from functools import wraps

from basstler.review_triage.name_scopes import ScopeReader
from basstler.review_triage.python_source import NameBindings, PythonSource


class FunctionWrapperName(StrEnum):
    """
    The names of the standard library's decorator giving a wrapper the name and
    documentation of the function it wraps.
    """

    MODULE = wraps.__module__
    """
    The module that provides it.
    """

    DECORATOR = wraps.__name__
    """
    The decorator itself.
    """


@dataclass(frozen=True, kw_only=True)
class ForwardingWrapper:
    """
    A wrapper calling the function it wraps with every argument it got, unchanged.
    """

    leading_parameters: tuple[str, ...]
    """
    The parameters it takes before its ``*`` and ``**`` parameters.
    """

    @classmethod
    def returned_by(
        cls, *, decorator: ast.FunctionDef | ast.AsyncFunctionDef, imports: NameBindings
    ) -> ForwardingWrapper | None:
        """
        :param decorator: An undecorated function of one parameter.
        :param imports: The names its file imports.
        :return: The wrapper it defines and returns, ``None`` when it does anything else
            or the wrapper may treat an argument passed by keyword otherwise.
        """
        body = [
            statement
            for statement in decorator.body
            if not PythonSource.is_documentation(statement=statement)
        ]
        if len(body) != 2:
            return None
        wrapper, returned = body
        if not (
            isinstance(wrapper, ast.FunctionDef)
            and isinstance(returned, ast.Return)
            and isinstance(returned.value, ast.Name)
            and returned.value.id == wrapper.name
        ):
            return None
        definition = WrapperDefinition(
            node=wrapper, wrapped_name=decorator.args.args[0].arg
        )
        if not definition.passes_arguments_on(imports=imports):
            return None
        return cls(
            leading_parameters=tuple(parameter.arg for parameter in wrapper.args.args)
        )


@dataclass(frozen=True, kw_only=True)
class WrapperDefinition:
    """
    A function a decorator defines to take the place of what it decorates.
    """

    node: ast.FunctionDef
    """
    The function's definition.
    """

    wrapped_name: str
    """
    The decorator's parameter, holding the wrapped function.
    """

    def passes_arguments_on(self, *, imports: NameBindings) -> bool:
        """
        :param imports: The names its file imports.
        :return: Whether it collects its arguments with ``*`` and ``**`` only to call
            the wrapped function with all of them.
        """
        arguments = self.node.args
        if (
            arguments.posonlyargs
            or arguments.defaults
            or arguments.kwonlyargs
            or arguments.vararg is None
            or arguments.kwarg is None
            or not self.decorators_keep_it_callable(imports=imports)
        ):
            return False
        collected = {arguments.vararg.arg, arguments.kwarg.arg}
        if not (collected | {self.wrapped_name}).isdisjoint(self.rebound_names):
            return False
        nodes = [node for part in self.node.body for node in ast.walk(part)]
        passed_on = {
            name
            for call in nodes
            if isinstance(call, ast.Call) and self.is_forwarding(call=call)
            for name in ast.walk(call)
        }
        return bool(passed_on) and all(
            node in passed_on
            for node in nodes
            if isinstance(node, ast.Name) and node.id in collected
        )

    def decorators_keep_it_callable(self, *, imports: NameBindings) -> bool:
        """
        :param imports: The names its file imports.
        :return: Whether each of its decorators is :func:`functools.wraps` of the
            wrapped function.
        """
        return all(
            isinstance(decorator, ast.Call)
            and imports.refers_to(
                expression=decorator.func,
                module=FunctionWrapperName.MODULE,
                member=FunctionWrapperName.DECORATOR,
            )
            and [ast.unparse(argument) for argument in decorator.args]
            == [self.wrapped_name]
            and not decorator.keywords
            for decorator in self.node.decorator_list
        )

    @property
    def rebound_names(self) -> frozenset[str]:
        """
        The names it or a function inside it binds, but for its own parameters.
        """
        reader = ScopeReader()
        names = {self.node.name}
        for statement in self.node.body:
            for node in ast.walk(statement):
                names.update(bound.name for bound in reader.named_bindings(node=node))
                if isinstance(node, ast.arg):
                    names.add(node.arg)
                if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
                    names.add(node.id)
        return frozenset(names)

    def is_forwarding(self, *, call: ast.Call) -> bool:
        """
        :param call: A call in its body.
        :return: Whether it calls the wrapped function with exactly the wrapper's
            parameters, in order.
        """
        arguments = self.node.args
        passed = [ast.unparse(part) for part in (*call.args, *call.keywords)]
        return ast.unparse(call.func) == self.wrapped_name and passed == [
            *(parameter.arg for parameter in arguments.args),
            f"*{arguments.vararg.arg}",
            f"**{arguments.kwarg.arg}",
        ]
