"""
Finds attribute chains that reach through an input into what its attributes hold.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import FunctionSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker

# %% the chain


@dataclass(frozen=True)
class AttributeChain:
    """
    A name and the attributes read one after the other from it.
    """

    expression: ast.Attribute
    """
    The whole chain.
    """

    root_name: str
    """
    The name it starts at.
    """

    attribute_names: tuple[str, ...]
    """
    The attributes, in the order they are read.
    """

    @classmethod
    def from_expression(cls, expression: ast.expr) -> AttributeChain | None:
        """
        :param expression: Any expression.
        :return: The chain it is; none where it is no chain, or one that starts at
            something other than a name.
        """
        names: list[str] = []
        step = expression
        while isinstance(step, ast.Attribute):
            names.append(step.attr)
            step = step.value
        if not names or not isinstance(step, ast.Name):
            return None
        return cls(expression, step.id, tuple(reversed(names)))

    @property
    def passes_through_a_class(self) -> bool:
        """
        Whether an attribute is named as a class or a constant, such as an enum member,
        or is one of Python's own, such as ``__class__``.
        """
        return any(
            name[0].isupper() or name.startswith("__") for name in self.attribute_names
        )


# %% the check


@dataclass(frozen=True)
class AttributeChainChecker(SourceChecker):
    """
    Reports, once per function, each chain longer than its input's limit.

    A test or fixture cannot choose what pytest gives it, so it is left out. The method
    a chain ends in when it is called, and the ``value`` of an enum member, count as no
    attribute.
    """

    instance_attribute_limit: int = 2
    """
    How many attributes in a row a method may read from its own instance.
    """

    parameter_attribute_limit: int = 1
    """
    How many attributes in a row a function may read from another parameter.
    """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for function in module.functions:
            if not function.is_run_by_pytest:
                yield from self.violations_of_function(function)

    def violations_of_function(
        self, function: FunctionSource
    ) -> Iterator[CodeRuleViolation]:
        """
        :param function: A function or method.
        :return: A violation for the first use of each chain reaching too far.
        """
        limits = self.attribute_limits(function)
        reported: set[str] = set()
        for chain in self.chains(function):
            written = function.module.text_of(chain.expression)
            if (
                chain.root_name not in limits
                or len(chain.attribute_names) <= limits[chain.root_name]
                or chain.passes_through_a_class
                or written in reported
            ):
                continue
            reported.add(written)
            yield CodeRuleViolation(
                function.path,
                chain.expression.lineno,
                chain.expression.end_lineno or chain.expression.lineno,
                f"`{written}` in `{function.name}` reaches a value its signature "
                f"does not show; pass or hold `{chain.attribute_names[-1]}`, or ask "
                f"`{chain.root_name}` for it",
            )

    def attribute_limits(self, function: FunctionSource) -> dict[str, int]:
        """
        :param function: A function or method.
        :return: How many attributes a chain may read, by the input it starts at. A
            class, and a name the body binds again, is no input.
        """
        rebound = function.assigned_names | {
            node.arg for node in function.body_nodes if isinstance(node, ast.arg)
        }
        limits = {
            parameter.arg: self.parameter_attribute_limit
            for parameter in function.parameters
            if parameter is not function.bound_parameter
        }
        if function.is_instance_method:
            limits[function.bound_parameter.arg] = self.instance_attribute_limit
        return {name: limit for name, limit in limits.items() if name not in rebound}

    @staticmethod
    def chains(function: FunctionSource) -> Iterator[AttributeChain]:
        """
        :param function: A function or method.
        :return: Each longest chain in its body, without the method it is called for
            and without the ``value`` it ends in.
        """
        nodes = function.body_nodes
        continued = {node.value for node in nodes if isinstance(node, ast.Attribute)}
        called = {node.func for node in nodes if isinstance(node, ast.Call)}
        for node in nodes:
            if not isinstance(node, ast.Attribute) or node in continued:
                continue
            reached = node.value if node in called else node
            if isinstance(reached, ast.Attribute) and reached.attr == "value":
                reached = reached.value
            chain = AttributeChain.from_expression(reached)
            if chain is not None:
                yield chain
