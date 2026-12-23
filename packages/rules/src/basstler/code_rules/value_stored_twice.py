"""
Finds values passed or stored beside the object that holds them already.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import ClassSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker

# %% values declared side by side


@dataclass(frozen=True, eq=False, kw_only=True)
class NeighbouringValue:
    """
    A field or parameter, among those its class or function declares with it.
    """

    name: str
    """
    What it is read by.
    """

    annotation: ast.expr
    """
    Its type, as written.
    """

    module: ModuleSource
    """
    The module its type is written in.
    """

    has_default: bool
    """
    Whether it may be left out.
    """

    node: ast.AST
    """
    Where it is declared.
    """

    @property
    def type_meant(self) -> ClassSource | type | str:
        """
        The class it is annotated with, or the annotation's text where the repository
        and the standard library define no such class.
        """
        return self.module.annotated_class(annotation=self.annotation) or ast.unparse(
            self.module.required_type(annotation=self.annotation)
        )

    @property
    def is_optional(self) -> bool:
        """
        Whether its type allows ``None``.
        """
        return (
            self.module.required_type(annotation=self.annotation) is not self.annotation
            and str(None) in ast.unparse(self.annotation)
        ) or "Optional" in ast.unparse(self.annotation)


# %% the check


@dataclass(frozen=True, kw_only=True)
class ValueStoredTwiceChecker(SourceChecker):
    """
    Reports each field and parameter outside the tests declared beside an object of a
    class of the repository that requires a field of the same name and class.
    """

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        for definition in module.classes:
            fields = tuple(
                NeighbouringValue(
                    name=field.name,
                    annotation=field.annotation,
                    module=field.owner.module,
                    has_default=field.has_default,
                    node=field.node,
                )
                for field in definition.fields_with_inherited.values()
            )
            own = {field.node for field in definition.fields}
            yield from self.violations_among(
                values=fields,
                reported=own,
                module=module,
                declared_by=definition.node.name,
            )
        for function in module.functions:
            if not function.signature_is_its_own:
                continue
            stored = (
                function.parameters_stored_unchanged
                if function.name == "__init__"
                else frozenset()
            )
            parameters = tuple(
                NeighbouringValue(
                    name=parameter.arg,
                    annotation=parameter.annotation,
                    module=module,
                    has_default=parameter in function.parameters_with_default,
                    node=parameter,
                )
                for parameter in function.parameters
                if parameter.annotation is not None
            )
            yield from self.violations_among(
                values=parameters,
                reported={
                    value.node for value in parameters if value.name not in stored
                },
                module=module,
                declared_by=function.name,
            )

    @classmethod
    def violations_among(
        cls,
        *,
        values: tuple[NeighbouringValue, ...],
        reported: set[ast.AST],
        module: ModuleSource,
        declared_by: str,
    ) -> Iterator[CodeRuleViolation]:
        """
        :param values: The values one class or function declares.
        :param reported: Where those are declared that a violation may be about.
        :param module: The module declaring the class or function.
        :param declared_by: The name of the class or function.
        :return: A violation for each value another one holds already.
        """
        for value in values:
            if value.node not in reported or not isinstance(
                value.type_meant, ClassSource
            ):
                continue
            holder = cls.holder_of(value=value, values=values)
            if holder is not None:
                yield CodeRuleViolation(
                    path=module.path,
                    first_line=value.node.lineno,
                    last_line=value.node.lineno,
                    description=f"`{declared_by}` takes `{value.name}` beside "
                    f"`{holder.name}`, which holds it as `{holder.name}.{value.name}`; "
                    "read it from there",
                )

    @classmethod
    def holder_of(
        cls, *, value: NeighbouringValue, values: tuple[NeighbouringValue, ...]
    ) -> NeighbouringValue | None:
        """
        :param value: A value.
        :param values: Every value declared with it, itself included.
        :return: The one whose class, neither the value's own nor a dictionary's,
            requires a field of the same name and type.
        """
        for holder in values:
            definition = holder.type_meant
            if (
                holder is value
                or holder.is_optional
                or not isinstance(definition, ClassSource)
                or definition is value.type_meant
                or definition.is_typed_dictionary
            ):
                continue
            field = definition.fields_with_inherited.get(value.name)
            if field is None or field.has_default:
                continue
            held = NeighbouringValue(
                name=field.name,
                annotation=field.annotation,
                module=field.owner.module,
                has_default=field.has_default,
                node=field.node,
            )
            if held.type_meant == value.type_meant:
                return holder
        return None
