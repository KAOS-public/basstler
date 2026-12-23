"""
Finds values annotated with a plain type where a class for what they are exists.
"""

from __future__ import annotations

import ast
import os
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.module_source import (
    ClassSource,
    FieldSource,
    FunctionSource,
    ModuleSource,
)
from basstler.code_rules.source_checker import SourceChecker

PATH_CALLS = frozenset({"builtins.open", "pathlib.Path"})
"""
The calls taking the path of a file first, beside those of :mod:`os.path`.
"""

# %% the plain types


class PlainType(StrEnum):
    """
    The types that hold a value without saying what it is.
    """

    TEXT = str.__name__
    """
    Any text.
    """

    WHOLE_NUMBER = int.__name__
    """
    Any whole number.
    """

    NUMBER = float.__name__
    """
    Any number.
    """


class PathWord(StrEnum):
    """
    The last words of the names that say a value is where a file or directory is.
    """

    PATH = "path"
    """
    The path itself.
    """

    FILE = "file"
    """
    The file it leads to.
    """

    DIRECTORY = "directory"
    """
    The directory it leads to.
    """

    SHORT_DIRECTORY = "dir"
    """
    The same, abbreviated.
    """

    FOLDER = "folder"
    """
    The same, as a desktop calls it.
    """

    ROOT = "root"
    """
    The directory others are in.
    """

    WORKING_DIRECTORY = "cwd"
    """
    The directory a program runs in.
    """


# %% an annotated value


@dataclass(frozen=True, kw_only=True)
class AnnotatedValue:
    """
    A field, parameter or result, as its declaration shows it.
    """

    name: str
    """
    What it is read by.
    """

    annotation: ast.expr
    """
    Its type, as written.
    """

    node: ast.AST
    """
    Where it is declared.
    """

    owner: ClassSource | None
    """
    The class declaring it or its function, ``None`` for a function's own value.
    """

    scope: tuple[ast.AST, ...]
    """
    The code that reads it by its name.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class PrimitiveForConceptChecker(SourceChecker):
    """
    Reports each field, parameter and property outside the tests that has a
    :class:`PlainType` and either the name of a class of the repository, or the name and
    the use of a file's path.

    A value the class is made from is left alone: one its own methods take, or one the
    code reading it hands to the class.
    """

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        for value in self.annotated_values(module=module):
            annotation = module.required_type(annotation=value.annotation)
            if not isinstance(annotation, ast.Name) or annotation.id not in set(
                PlainType
            ):
                continue
            class_name = self.class_standing_for(
                value=value, module=module, is_text=annotation.id == PlainType.TEXT
            )
            if class_name is not None:
                yield CodeRuleViolation(
                    path=module.path,
                    first_line=value.node.lineno,
                    last_line=value.node.lineno,
                    description=f"`{value.name}` is a plain `{annotation.id}`, though "
                    f"`{class_name}` is the class for it; use the class, or name the "
                    "value for the part of it that it holds",
                )

    @classmethod
    def class_standing_for(
        cls, *, value: AnnotatedValue, module: ModuleSource, is_text: bool
    ) -> str | None:
        """
        :param value: A value of a plain type.
        :param module: The module declaring it.
        :param is_text: Whether that type is text.
        :return: The name of the class for what it is; none when there is none, or when
            the value is what the class is made from.
        """
        words = tuple(IdentifierWords.split(identifier=value.name))
        definition = module.class_index.classes_by_words.get(words)
        if definition is None:
            is_path = (
                is_text
                and words[-1:] != ()
                and words[-1] in set(PathWord)
                and cls.is_used_as_path(value=value, module=module)
            )
            return Path.__name__ if is_path else None
        name = definition.node.name
        is_made_from_it = value.owner is not None and (
            value.owner is definition or definition in value.owner.ancestors
        )
        is_handed_to_it = any(
            isinstance(node, ast.Name) and node.id == name
            for statement in value.scope
            for call in ast.walk(statement)
            if isinstance(call, ast.Call)
            for node in ast.walk(call)
        )
        return None if is_made_from_it or is_handed_to_it else name

    @staticmethod
    def is_used_as_path(*, value: AnnotatedValue, module: ModuleSource) -> bool:
        """
        :param value: A text.
        :param module: The module declaring it.
        :return: Whether the code reading it opens the file it names, or takes it apart
            as a path.
        """
        for statement in value.scope:
            for node in ast.walk(statement):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                first = node.args[0]
                reads_it = (isinstance(first, ast.Name) and first.id == value.name) or (
                    isinstance(first, ast.Attribute)
                    and first.attr == value.name
                    and isinstance(first.value, ast.Name)
                    and first.value.id == "self"
                )
                called = module.qualified_name(expression=node.func) or ""
                if reads_it and (
                    called in PATH_CALLS or called.startswith(f"{os.__name__}.path.")
                ):
                    return True
        return False

    # %% the values

    @classmethod
    def annotated_values(cls, *, module: ModuleSource) -> Iterator[AnnotatedValue]:
        """
        :param module: A module.
        :return: Each annotated value whose type the module itself chooses.
        """
        for definition in module.classes:
            if definition.is_resolved:
                for field in definition.fields:
                    if not definition.inherits(member_name=field.name):
                        yield cls.value_of_field(field=field)
        for function in module.functions:
            if function.signature_is_its_own:
                yield from cls.values_of_function(function=function)

    @staticmethod
    def value_of_field(*, field: FieldSource) -> AnnotatedValue:
        """
        :return: The field as a value its whole class reads.
        """
        return AnnotatedValue(
            name=field.name,
            annotation=field.annotation,
            node=field.node,
            owner=field.owner,
            scope=(field.owner.node,),
        )

    @staticmethod
    def values_of_function(*, function: FunctionSource) -> Iterator[AnnotatedValue]:
        """
        :param function: A function whose signature is its own.
        :return: Its parameters, but for the fields an initializer stores, and the value
            of a property.
        """
        fields = (
            function.parameters_stored_unchanged
            if function.name == "__init__"
            else frozenset()
        )
        for parameter in function.parameters:
            if parameter.annotation is not None and parameter.arg not in fields:
                yield AnnotatedValue(
                    name=parameter.arg,
                    annotation=parameter.annotation,
                    node=parameter,
                    owner=function.owner,
                    scope=tuple(function.node.body),
                )
        if function.is_decorated_with(property) and function.node.returns is not None:
            yield AnnotatedValue(
                name=function.name,
                annotation=function.node.returns,
                node=function.node,
                owner=function.owner,
                scope=(),
            )
