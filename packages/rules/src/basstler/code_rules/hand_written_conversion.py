"""
Finds methods converting between a class and JSON data one field at a time.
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
class HandWrittenConversionChecker(SourceChecker):
    """
    Reports each method outside the tests that writes at least
    :attr:`fewest_repeated_names` of its fields into a dictionary, or reads as many
    arguments of its class from one, under the names they have already.
    """

    fewest_repeated_names: int = 2
    """
    How many fields a conversion repeats before a library should do it.
    """

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        for method in module.functions:
            if method.bound_parameter is None or method.is_nested:
                continue
            for verb, names in (
                ("writes", self.names_written(method=method)),
                ("reads", self.names_read(method=method)),
            ):
                if len(names) >= self.fewest_repeated_names:
                    yield CodeRuleViolation(
                        path=module.path,
                        first_line=method.first_line,
                        last_line=method.last_line,
                        description=f"`{method.owner.node.name}.{method.name}` {verb} "
                        f"{', '.join(f'`{name}`' for name in names)} by hand under the "
                        "names the fields have already; let the shared base class or "
                        "library convert the object",
                    )

    @staticmethod
    def returned_values(*, method: FunctionSource) -> Iterator[ast.expr]:
        """
        :param method: A method.
        :return: Each value it returns, and each a variable it returns is assigned.
        """
        returned = [
            node.value
            for node in method.body_nodes
            if isinstance(node, ast.Return) and node.value is not None
        ]
        yield from returned
        variables = {node.id for node in returned if isinstance(node, ast.Name)}
        for node in method.body_nodes:
            if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
                targets = (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
                if any(
                    isinstance(target, ast.Name) and target.id in variables
                    for target in targets
                ):
                    yield node.value

    @classmethod
    def names_written(cls, *, method: FunctionSource) -> list[str]:
        """
        :param method: A method.
        :return: The keys of a dictionary it returns that hold the attribute of the
            instance with the same name.
        """
        return [
            key.value
            for value in cls.returned_values(method=method)
            if isinstance(value, ast.Dict)
            for key, entry in zip(value.keys, value.values, strict=True)
            if isinstance(key, ast.Constant)
            and any(
                isinstance(node, ast.Attribute)
                and node.attr == key.value
                and isinstance(node.value, ast.Name)
                and node.value.id == method.bound_parameter.arg
                for node in ast.walk(entry)
            )
        ]

    @classmethod
    def names_read(cls, *, method: FunctionSource) -> list[str]:
        """
        :param method: A method.
        :return: The keyword arguments it makes an instance with that it reads from a
            parameter under the same key.
        """
        makers = {method.bound_parameter.arg, method.owner.node.name}
        parameters = {parameter.arg for parameter in method.parameters}
        return [
            keyword.arg
            for value in cls.returned_values(method=method)
            if isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id in makers
            for keyword in value.keywords
            if any(
                cls.key_read(node=node, sources=parameters) == keyword.arg
                for node in ast.walk(keyword.value)
            )
            and keyword.arg is not None
        ]

    @staticmethod
    def key_read(*, node: ast.AST, sources: set[str]) -> str | None:
        """
        :param node: Part of an expression.
        :param sources: The names of the parameters that may hold the data.
        :return: The key *node* itself reads from one of them; none when it reads none.
        """
        if isinstance(node, ast.Subscript):
            source, key = node.value, node.slice
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in (dict.get.__name__, dict.pop.__name__)
            and node.args
        ):
            source, key = node.func.value, node.args[0]
        else:
            return None
        if (
            isinstance(source, ast.Name)
            and source.id in sources
            and isinstance(key, ast.Constant)
            and isinstance(key.value, str)
        ):
            return key.value
        return None
