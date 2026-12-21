"""
Finds annotations that leave a type out: ``Any``, ``object`` and a ``dict`` without the
types of its keys and values.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import FunctionSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker

# %% what leaves a type out


class CatchAllType(StrEnum):
    """
    The types every value has, by dotted name.
    """

    ANY = "typing.Any"
    """
    Switches type checking off.
    """

    OBJECT = "builtins.object"
    """
    Allows every value and nothing to be done with it.
    """


class DictionaryType(StrEnum):
    """
    The dictionary types, by dotted name, which say nothing until they are given the
    types of their keys and values.
    """

    BUILTIN = "builtins.dict"
    """
    The spelling of current Python.
    """

    TYPING = "typing.Dict"
    """
    Its older name.
    """


class RawJSONMethod(StrEnum):
    """
    The methods that turn a class into raw JSON or back, whose raw side has no type.
    """

    FROM_JSON = "from_json"
    """
    Reads one out of raw JSON.
    """

    TO_JSON = "to_json"
    """
    Writes one as raw JSON.
    """


# %% the annotation


@dataclass(frozen=True)
class SourceAnnotation:
    """
    One annotation in a module.
    """

    expression: ast.expr
    """
    What stands after the colon or the arrow.
    """

    module: ModuleSource
    """
    The file whose imports tell what its names mean.
    """

    @property
    def untyped_parts(self) -> list[str]:
        """
        The parts of it that leave a type out, as written.
        """
        return list(dict.fromkeys(self.untyped_parts_of(self.expression)))

    def untyped_parts_of(self, expression: ast.expr) -> Iterator[str]:
        """
        :param expression: Part of the annotation, or all of it.
        :return: The names in it that leave a type out.
        """
        if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
            yield from self.untyped_parts_of(
                ast.parse(expression.value.strip(), mode="eval").body
            )
            return
        if isinstance(expression, ast.Name | ast.Attribute):
            name = self.module.qualified_name(expression)
            if name in {*CatchAllType, *DictionaryType}:
                yield ast.unparse(expression)
            return
        if isinstance(expression, ast.Subscript):
            yield from self.untyped_parts_of_subscript(expression)
            return
        for child in ast.iter_child_nodes(expression):
            if isinstance(child, ast.expr):
                yield from self.untyped_parts_of(child)

    def untyped_parts_of_subscript(self, expression: ast.Subscript) -> Iterator[str]:
        """
        :param expression: A type given its arguments.
        :return: The names in the arguments that leave a type out; the values of a
            ``Literal`` and the metadata of an ``Annotated`` are no types.
        """
        generic = self.module.qualified_name(expression.value)
        if generic == "typing.Literal":
            return
        if generic == "typing.Annotated" and isinstance(expression.slice, ast.Tuple):
            yield from self.untyped_parts_of(expression.slice.elts[0])
            return
        yield from self.untyped_parts_of(expression.slice)


# %% the check


@dataclass(frozen=True)
class UntypedAnnotationChecker(SourceChecker):
    """
    Reports each parameter, return value and field whose annotation leaves a type out.

    A parameter collecting any arguments passes them on, and has no one type. A class
    with a base in another file may be a payload model, or override what that base
    declares, so nothing in it is reported.
    """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for function in module.functions:
            if function.signature_is_its_own and function.name.strip("_") not in set(
                RawJSONMethod
            ):
                yield from self.violations_of_signature(function)
        for definition in module.classes:
            if not definition.is_resolved:
                continue
            for statement in definition.node.body:
                if isinstance(statement, ast.AnnAssign):
                    yield from self.violations_of(
                        SourceAnnotation(statement.annotation, module),
                        f"{module.text_of(statement.target)}: "
                        f"{module.text_of(statement.annotation)}",
                    )

    def violations_of_signature(
        self, function: FunctionSource
    ) -> Iterator[CodeRuleViolation]:
        """
        :param function: A function whose signature is its own.
        :return: A violation for each parameter, and for the return value, whose
            annotation leaves a type out.
        """
        module = function.module
        arguments = function.node.args
        collected = (arguments.vararg, arguments.kwarg)
        for parameter in function.parameters:
            if parameter.annotation is not None and parameter not in collected:
                yield from self.violations_of(
                    SourceAnnotation(parameter.annotation, module),
                    module.text_of(parameter),
                )
        if function.node.returns is not None:
            yield from self.violations_of(
                SourceAnnotation(function.node.returns, module),
                f"{function.name}(...) -> {module.text_of(function.node.returns)}",
            )

    @staticmethod
    def violations_of(
        annotation: SourceAnnotation, written: str
    ) -> Iterator[CodeRuleViolation]:
        """
        :param written: The annotation with what it annotates, as the source has it.
        :return: One violation where the annotation leaves a type out, else none.
        """
        parts = annotation.untyped_parts
        if parts:
            expression = annotation.expression
            yield CodeRuleViolation(
                annotation.module.path,
                expression.lineno,
                expression.end_lineno or expression.lineno,
                f"`{written}` leaves the type out where it says "
                f"{', '.join(f'`{part}`' for part in parts)}; name the type, or model "
                f"the data as a class",
            )
