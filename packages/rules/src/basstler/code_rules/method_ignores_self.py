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
    ClassSource,
    FunctionSource,
    ModuleSource,
    StandardModule,
)
from basstler.code_rules.source_checker import SourceChecker

METHOD_PRESERVING_DECORATORS = frozenset(
    StandardModule.qualified_name(target=decorator)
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


@dataclass(frozen=True, kw_only=True)
class MethodIgnoresSelfChecker(SourceChecker):
    """
    Reports each method that never mentions its instance and reads one other object of
    the repository, whose class is where it belongs.

    A method something else may require to be a method is left alone, as an override, a
    test or a hook's default is.
    """

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        for method in module.functions:
            if not self.is_free_to_move(function=method) or self.uses_instance(
                method=method
            ):
                continue
            read = self.objects_read(method=method)
            if len(read) == 1 and not self.is_one_of_a_family(method=method):
                (parameter, definition), *_ = read.items()
                yield self.violation(
                    method=method, parameter=parameter, definition=definition
                )

    @staticmethod
    def is_free_to_move(*, function: FunctionSource) -> bool:
        """
        :param function: A function or method.
        :return: Whether it is a method with a body of its own that nothing seen in the
            repository requires on its class.
        """
        if not function.is_instance_method or not function.signature_is_its_own:
            return False
        name = function.name
        is_called_by_python = name.startswith("__") and name.endswith("__")
        return not (
            is_called_by_python
            or function.is_stub
            or function.owner.is_defined_in_a_function
            or function.owner.is_overridden(member_name=name)
            or set(function.decorator_names) - METHOD_PRESERVING_DECORATORS
        )

    @staticmethod
    def uses_instance(*, method: FunctionSource) -> bool:
        """
        :param method: A method taking its instance.
        :return: Whether its body mentions the instance, by name or through ``super``.
        """
        instance_names = {method.bound_parameter.arg, super.__name__, "__class__"}
        return any(
            isinstance(node, ast.Name) and node.id in instance_names
            for node in method.body_nodes
        )

    @staticmethod
    def is_one_of_a_family(*, method: FunctionSource) -> bool:
        """
        :param method: A method.
        :return: Whether its class has another method taking the same parameters, as the
            handlers a caller chooses between do.
        """
        taken = [ast.dump(parameter) for parameter in method.parameters]
        return any(
            [ast.dump(parameter) for parameter in other.parameters] == taken
            for other in method.module.functions
            if other.owner is method.owner and other is not method
        )

    @staticmethod
    def objects_read(*, method: FunctionSource) -> dict[ast.arg, ClassSource]:
        """
        :param method: A method.
        :return: The class of each parameter whose attributes its body reads, for those
            the repository defines outside its tests.
        """
        read = {
            node.value.id
            for node in method.body_nodes
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
        }
        classes = {
            parameter: method.module.annotated_class(annotation=parameter.annotation)
            for parameter in method.parameters
            if parameter.arg in read and parameter.annotation is not None
        }
        return {
            parameter: definition
            for parameter, definition in classes.items()
            if isinstance(definition, ClassSource) and not definition.module.is_test
        }

    @staticmethod
    def violation(
        *, method: FunctionSource, parameter: ast.arg, definition: ClassSource
    ) -> CodeRuleViolation:
        """
        :param method: A method that ignores its instance.
        :param parameter: The one parameter it reads.
        :param definition: The class of that parameter.
        :return: Its violation, naming the class it belongs on.
        """
        return CodeRuleViolation(
            path=method.path,
            first_line=method.first_line,
            last_line=method.last_line,
            description=f"method `{method.owner.node.name}.{method.name}` uses nothing "
            f"of `{method.bound_parameter.arg}` and reads "
            f"`{method.module.text_of(node=parameter)}`; move it to "
            f"`{definition.node.name}`",
        )
