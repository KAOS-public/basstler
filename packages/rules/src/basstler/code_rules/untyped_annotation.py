"""
Finds annotations that leave a type out: ``Any``, ``object`` and a ``dict`` without the
types of its keys and values.
"""

from __future__ import annotations

import ast
import functools
from abc import ABC, abstractmethod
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


class MappingType(StrEnum):
    """
    The abstract mappings, by dotted name, which hold a dictionary.
    """

    READ_ONLY = "collections.abc.Mapping"
    """
    Offers no way to change it.
    """

    MUTABLE = "collections.abc.MutableMapping"
    """
    Can be changed.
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
    def parsed_expression(self) -> ast.expr:
        """
        The annotation, read out of the text it is quoted in where it is quoted.
        """
        quoted = self.expression
        if isinstance(quoted, ast.Constant) and isinstance(quoted.value, str):
            return ast.parse(quoted.value.strip(), mode="eval").body
        return quoted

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

    def holds_raw_dictionary(self) -> bool:
        """
        :return: Whether a dictionary in it leaves the type of its values out.
        """
        mappings = {*DictionaryType, *MappingType}
        nodes = tuple(ast.walk(self.parsed_expression))
        given_arguments = {
            node.value: node.slice for node in nodes if isinstance(node, ast.Subscript)
        }
        for node in nodes:
            if not isinstance(node, ast.Name | ast.Attribute):
                continue
            if self.module.qualified_name(node) not in mappings:
                continue
            arguments = given_arguments.get(node)
            if not isinstance(arguments, ast.Tuple):
                return True
            if self.module.qualified_name(arguments.elts[-1]) in set(CatchAllType):
                return True
        return False


@dataclass(frozen=True)
class DeclaredAnnotation(SourceAnnotation):
    """
    An annotation with what it annotates and how the file reads that.
    """

    written: str
    """
    The annotation with what it annotates, as the source has it.
    """

    read_as: str
    """
    The expression whose value has the annotated type, or that is called to get it.
    """

    is_called: bool
    """
    Whether :attr:`read_as` is called to get the value.
    """

    readers: tuple[FunctionSource, ...]
    """
    The functions of the file in which :attr:`read_as` means what is annotated.
    """

    @property
    def is_read_by_fixed_key(self) -> bool:
        """
        Whether a reader looks a key up in it, or in an element of it, that the source
        names.
        """
        return any(self.is_read_by_fixed_key_in(reader) for reader in self.readers)

    def is_read_by_fixed_key_in(self, reader: FunctionSource) -> bool:
        """
        :param reader: One of :attr:`readers`.
        :return: Whether it looks up a key the source names.
        """
        nodes = reader.body_nodes
        local_names = {
            node.target.id
            for node in nodes
            if isinstance(node, ast.For | ast.comprehension)
            and isinstance(node.target, ast.Name)
            and self.is_value(node.iter, set())
        } | {
            target.id
            for node in nodes
            if isinstance(node, ast.Assign) and self.is_value(node.value, set())
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        for node in nodes:
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                looked_up_in, key = node.value, node.slice
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == dict.get.__name__
                and node.args
            ):
                looked_up_in, key = node.func.value, node.args[0]
            else:
                continue
            if self.is_fixed_key(key) and self.is_value(looked_up_in, local_names):
                return True
        return False

    def is_value(self, expression: ast.expr, local_names: set[str]) -> bool:
        """
        :param expression: An expression in one of :attr:`readers`.
        :param local_names: The names that reader gives the value or its elements.
        :return: Whether it is the annotated value or an element of it.
        """
        while isinstance(expression, ast.Subscript) and not self.is_fixed_key(
            expression.slice
        ):
            expression = expression.value
        if isinstance(expression, ast.Name) and expression.id in local_names:
            return True
        if not self.is_called:
            return ast.unparse(expression) == self.read_as
        return (
            isinstance(expression, ast.Call)
            and ast.unparse(expression.func) == self.read_as
        )

    @staticmethod
    def is_fixed_key(key: ast.expr) -> bool:
        """
        :param key: What a dictionary is looked up by.
        :return: Whether it is a literal text, or a constant such as an enum member.
        """
        if isinstance(key, ast.Constant):
            return isinstance(key.value, str)
        return any(
            isinstance(node, ast.Attribute) and node.attr.isupper()
            for node in ast.walk(key)
        )


# %% the check


@dataclass(frozen=True)
class AnnotationChecker(SourceChecker, ABC):
    """
    Finds annotations among those the file itself decides.

    A parameter collecting any arguments passes them on, and has no one type. A class
    with a base in another file may be a payload model, or override what that base
    declares, so none of its annotations is among them.
    """

    @abstractmethod
    def problem(self, annotation: DeclaredAnnotation) -> str | None:
        """
        :param annotation: One annotation.
        :return: What is wrong with it and how to fix it; none where nothing is.
        """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for annotation in self.annotations(module):
            problem = self.problem(annotation)
            if problem is not None:
                expression = annotation.expression
                yield CodeRuleViolation(
                    module.path,
                    expression.lineno,
                    expression.end_lineno or expression.lineno,
                    problem,
                )

    def annotations(self, module: ModuleSource) -> Iterator[DeclaredAnnotation]:
        """
        :param module: The module to read.
        :return: Each annotation of a parameter, return value and field it decides.
        """
        for function in module.functions:
            if function.signature_is_its_own:
                yield from self.annotations_of_signature(function)
        for definition in module.classes:
            if not definition.is_resolved:
                continue
            methods = tuple(
                function
                for function in module.functions
                if function.owner is definition
            )
            for statement in definition.node.body:
                if isinstance(statement, ast.AnnAssign):
                    field_name = module.text_of(statement.target)
                    yield DeclaredAnnotation(
                        statement.annotation,
                        module,
                        f"{field_name}: {module.text_of(statement.annotation)}",
                        f"self.{field_name}",
                        False,
                        methods,
                    )

    @staticmethod
    def annotations_of_signature(
        function: FunctionSource,
    ) -> Iterator[DeclaredAnnotation]:
        """
        :param function: A function whose signature is its own.
        :return: The annotation of each parameter and of the return value.
        """
        module = function.module
        arguments = function.node.args
        collected = (arguments.vararg, arguments.kwarg)
        for parameter in function.parameters:
            if parameter.annotation is not None and parameter not in collected:
                yield DeclaredAnnotation(
                    parameter.annotation,
                    module,
                    module.text_of(parameter),
                    parameter.arg,
                    False,
                    (function,),
                )
        returned = function.node.returns
        if returned is None:
            return
        is_method = function.owner is not None
        yield DeclaredAnnotation(
            returned,
            module,
            f"{function.name}(...) -> {module.text_of(returned)}",
            f"self.{function.name}" if is_method else function.name,
            not function.is_decorated_with(property, functools.cached_property),
            tuple(
                reader
                for reader in module.functions
                if not is_method or reader.owner is function.owner
            ),
        )


@dataclass(frozen=True)
class UntypedAnnotationChecker(AnnotationChecker):
    """
    Reports each parameter, return value and field whose annotation leaves a type out.
    """

    @override
    def problem(self, annotation: DeclaredAnnotation) -> str | None:
        parts = annotation.untyped_parts
        if not parts:
            return None
        return (
            f"`{annotation.written}` leaves the type out where it says "
            f"{', '.join(f'`{part}`' for part in parts)}; name the type, or model "
            f"the data as a class"
        )


@dataclass(frozen=True)
class FixedKeyDictionaryChecker(AnnotationChecker):
    """
    Reports each raw dictionary the file reads by keys its source names, so whose shape
    is known; a variant of :class:`UntypedAnnotationChecker` no rule names.
    """

    @override
    def problem(self, annotation: DeclaredAnnotation) -> str | None:
        if not (annotation.holds_raw_dictionary() and annotation.is_read_by_fixed_key):
            return None
        return (
            f"`{annotation.written}` is read by keys the code names; model the data "
            f"as a class"
        )
