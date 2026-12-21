"""
Finds methods that use nothing of the instance they are called on.
"""

from __future__ import annotations

import ast
import functools
import typing
from collections.abc import Iterator
from dataclasses import dataclass
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import (
    FunctionSource,
    ModuleSource,
    StandardModule,
)
from basstler.code_rules.source_checker import SourceChecker

METHOD_PRESERVING_DECORATORS = frozenset(
    StandardModule.qualified_name(decorator)
    for decorator in (
        property,
        functools.cache,
        functools.lru_cache,
        typing.final,
    )
)
"""
The decorators that leave a method called on its instance as any other.

A cached property gives each instance a value of its own, and what another one does is
not known.
"""

# %% the check


@dataclass(frozen=True)
class MethodIgnoresSelfChecker(SourceChecker):
    """
    Reports each method whose body never mentions its instance.

    A method something else may require to be a method is left alone: one that overrides,
    is overridden, is called by Python or by pytest, does nothing but answer with a
    constant as a hook's default does, or is on a class a function makes up.
    """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for function in module.functions:
            if self.is_free_to_move(function) and not self.uses_instance(function):
                yield self.violation(function)

    @staticmethod
    def is_free_to_move(function: FunctionSource) -> bool:
        """
        :param function: A function or method.
        :return: Whether it is a method with a body of its own that nothing seen in the
            file requires on its class.
        """
        if not function.is_instance_method or not function.signature_is_its_own:
            return False
        name = function.name
        is_called_by_python = name.startswith("__") and name.endswith("__")
        is_called_by_pytest = function.owner.node.name.startswith("Test") and (
            name.startswith(("test", "setup", "teardown"))
        )
        return not (
            is_called_by_python
            or is_called_by_pytest
            or function.is_stub
            or function.owner.is_defined_in_a_function
            or function.owner.is_overridden(name)
            or set(function.decorator_names) - METHOD_PRESERVING_DECORATORS
        )

    @staticmethod
    def uses_instance(method: FunctionSource) -> bool:
        """
        :param method: A method taking its instance.
        :return: Whether its body mentions the instance, by name or through ``super``.
        """
        instance_names = {method.bound_parameter.arg, super.__name__, "__class__"}
        return any(
            isinstance(node, ast.Name) and node.id in instance_names
            for node in method.body_nodes
        )

    def violation(self, method: FunctionSource) -> CodeRuleViolation:
        """
        :param method: A method that ignores its instance.
        :return: Its violation, naming the parameters whose fields it reads.
        """
        module = method.module
        read = self.parameters_read(method)
        parameters = ", ".join(f"`{module.text_of(parameter)}`" for parameter in read)
        return CodeRuleViolation(
            method.path,
            method.first_line,
            method.last_line,
            f"method `{method.owner.node.name}.{method.name}` uses nothing of "
            f"`{method.bound_parameter.arg}`; "
            + (
                f"it reads {parameters}, so move it to that class or make it a function"
                if read
                else "make it a function, or a static method where it belongs to the "
                "class"
            ),
        )

    @staticmethod
    def parameters_read(method: FunctionSource) -> list[ast.arg]:
        """
        :param method: A method.
        :return: Its annotated parameters whose attributes its body reads.
        """
        read = {
            node.value.id
            for node in method.body_nodes
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
        }
        return [
            parameter
            for parameter in method.parameters
            if parameter.annotation is not None and parameter.arg in read
        ]
