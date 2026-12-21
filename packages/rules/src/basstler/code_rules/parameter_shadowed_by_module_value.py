"""
Finds functions that take a value of a type and also read one of the module's own.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import FunctionSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker

# %% the module's values


@dataclass(frozen=True)
class ModuleValue:
    """
    A module-level name whose class the module's source shows.
    """

    name: str
    """
    What a function reads it by.
    """

    class_name: str
    """
    The dotted name of its class, bare for a class of the module itself.
    """

    source_text: str
    """
    The expression it is assigned.
    """

    part_names: frozenset[str]
    """
    The module's other values that expression is built from.
    """


@dataclass(frozen=True)
class ModuleValues:
    """
    The module-level values of one module.
    """

    module: ModuleSource
    """
    The file whose top-level assignments are read.
    """

    def class_name(self, expression: ast.expr) -> str | None:
        """
        :param expression: An annotation, or what a call calls.
        :return: The dotted name of the one class it names, its ``None`` left out; none
            for a builtin or typing construct, whose values share no concept.
        """
        if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
            expression = ast.parse(expression.value.strip(), mode="eval").body
        if isinstance(expression, ast.BinOp):
            members = [
                member
                for member in (expression.left, expression.right)
                if not isinstance(member, ast.Constant)
            ]
            return self.class_name(members[0]) if len(members) == 1 else None
        qualified_name = self.module.qualified_name(expression)
        if qualified_name is None:
            is_defined_here = isinstance(expression, ast.Name) and any(
                definition.node.name == expression.id
                for definition in self.module.classes
            )
            return expression.id if is_defined_here else None
        if qualified_name.startswith(("builtins.", "typing.")):
            return None
        return qualified_name

    def found(self) -> Iterator[ModuleValue]:
        """
        :return: Each module-level name annotated with a class, or assigned a call of
            one.
        """
        assigned = [
            statement
            for statement in self.module.tree.body
            if isinstance(statement, ast.Assign | ast.AnnAssign)
            and statement.value is not None
        ]
        value_names = {
            target.id
            for statement in assigned
            for target in self.targets(statement)
            if isinstance(target, ast.Name)
        } | {name for name in self.module.imported_names if name.isupper()}
        for statement in assigned:
            typed_by = (
                statement.annotation
                if isinstance(statement, ast.AnnAssign)
                else statement.value.func
                if isinstance(statement.value, ast.Call)
                else None
            )
            class_name = None if typed_by is None else self.class_name(typed_by)
            if class_name is None:
                continue
            parts = {
                node.id
                for node in ast.walk(statement.value)
                if isinstance(node, ast.Name) and node.id in value_names
            }
            for target in self.targets(statement):
                if isinstance(target, ast.Name):
                    yield ModuleValue(
                        target.id,
                        class_name,
                        self.module.text_of(statement.value),
                        frozenset(parts),
                    )

    @staticmethod
    def targets(statement: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
        """
        :return: The left-hand sides, several for a chained assignment.
        """
        if isinstance(statement, ast.AnnAssign):
            return [statement.target]
        return statement.targets


# %% the check


@dataclass(frozen=True)
class ParameterShadowedByModuleValueChecker(SourceChecker):
    """
    Reports each parameter whose function also reads a module-level value of the
    parameter's class, or a value one of those was built from.
    """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        module_values = ModuleValues(module)
        found = tuple(module_values.found())
        if not found:
            return
        for function in module.functions:
            for parameter in function.parameters:
                if parameter.annotation is None:
                    continue
                class_name = module_values.class_name(parameter.annotation)
                if class_name is None:
                    continue
                yield from self.violations_of_parameter(
                    function,
                    parameter,
                    [value for value in found if value.class_name == class_name],
                )

    @staticmethod
    def violations_of_parameter(
        function: FunctionSource, parameter: ast.arg, values: list[ModuleValue]
    ) -> Iterator[CodeRuleViolation]:
        """
        :param values: The module's values of the class of *parameter*.
        :return: One violation for each of *values* the function reads, itself or
            through a value it was built from.
        """
        module = function.module
        local_names = function.assigned_names | {
            argument.arg
            for argument in (*function.parameters, *function.body_nodes)
            if isinstance(argument, ast.arg)
        }
        read = {
            node.id
            for node in function.body_nodes
            if isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id not in local_names
        }
        for value in values:
            names = [value.name] if value.name in read else []
            names += sorted(value.part_names & read)
            if names:
                yield CodeRuleViolation(
                    function.path,
                    function.first_line,
                    function.last_line,
                    f"`{function.name}` takes `{module.text_of(parameter)}` and "
                    f"also reads {', '.join(f'`{name}`' for name in names)} from "
                    f"`{value.name} = {value.source_text}`; read the parameter, or "
                    f"take no parameter",
                )
