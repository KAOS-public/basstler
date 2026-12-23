"""
Finds methods and functions that only pass their parameters on to another call.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import FunctionSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker

# %% the check


@dataclass(frozen=True, kw_only=True)
class ForwardingMethodChecker(SourceChecker):
    """
    Reports each function and method outside the tests whose whole body calls another
    with its own parameters and nothing else.

    One something else asks for is left alone: an override, an overridden method, one
    Python calls, and one whose decorator adds behaviour, as a cache does.
    """

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        for function in module.functions:
            called = self.call_forwarded_to(function=function)
            if called is None or not self.is_free_to_go(function=function):
                continue
            name = f"{function.owner.node.name}." if function.owner else ""
            yield CodeRuleViolation(
                path=module.path,
                first_line=function.first_line,
                last_line=function.last_line,
                description=f"`{name}{function.name}` only forwards to "
                f"`{module.text_of(node=called)}`; call that directly",
            )

    @staticmethod
    def is_free_to_go(*, function: FunctionSource) -> bool:
        """
        :param function: A function or method.
        :return: Whether nothing seen in the repository asks for it.
        """
        name = function.name
        return function.signature_is_its_own and not (
            (name.startswith("__") and name.endswith("__"))
            or function.is_nested
            or set(function.decorator_names)
            - {"builtins.staticmethod", "builtins.classmethod"}
            or (
                function.owner is not None
                and function.owner.is_overridden(member_name=name)
            )
        )

    @classmethod
    def call_forwarded_to(cls, *, function: FunctionSource) -> ast.expr | None:
        """
        :param function: A function or method.
        :return: What its one statement calls with exactly its parameters; none when it
            does anything else.
        """
        if len(function.statements_after_docstring) != 1:
            return None
        (statement,) = function.statements_after_docstring
        if not isinstance(statement, ast.Return | ast.Expr):
            return None
        call = statement.value
        if isinstance(call, ast.Await):
            call = call.value
        if not isinstance(call, ast.Call) or not cls.is_reference(node=call.func):
            return None
        passed = [
            argument.value if isinstance(argument, ast.Starred) else argument
            for argument in (*call.args, *(keyword.value for keyword in call.keywords))
        ]
        if not all(isinstance(argument, ast.Name) for argument in passed):
            return None
        own = [
            parameter.arg
            for parameter in function.parameters
            if parameter is not function.bound_parameter
        ]
        return call.func if sorted(own) == sorted(node.id for node in passed) else None

    @staticmethod
    def is_reference(*, node: ast.expr) -> bool:
        """
        :param node: What is called.
        :return: Whether it is a name or an attribute of one, computing nothing.
        """
        while isinstance(node, ast.Attribute):
            node = node.value
        return isinstance(node, ast.Name)
