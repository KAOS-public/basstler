"""
Finds branches, commits, repositories and accounts annotated as plain text where a class
for them exists.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.module_source import (
    ClassSource,
    FieldSource,
    FunctionSource,
    ModuleSource,
)
from basstler.code_rules.source_checker import SourceChecker

# %% the concepts


class ConceptName(StrEnum):
    """
    The names that promise more than the text that names the thing.
    """

    BRANCH = "branch"
    """
    A branch of a repository, whose text is its name.
    """

    COMMIT = "commit"
    """
    A commit, whose text is its hash.
    """

    REPOSITORY = "repository"
    """
    A repository, whose text is its name or its address.
    """

    ACCOUNT = "account"
    """
    A user or an organization, whose text is its name.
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
    Reports each field, parameter and property outside the tests that is plain text,
    has a :class:`ConceptName` and shares it with a class of the repository.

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
            if (
                value.name in set(ConceptName)
                and isinstance(annotation, ast.Name)
                and annotation.id == str.__name__
                and self.class_exists_for(value=value, module=module)
            ):
                yield CodeRuleViolation(
                    path=module.path,
                    first_line=value.node.lineno,
                    last_line=value.node.lineno,
                    description=f"`{value.name}` is a plain `{annotation.id}`, though "
                    "the repository has a class of that name; take an object of it, or "
                    "say in the name which text it is, as `branch_name` does",
                )

    @staticmethod
    def class_exists_for(*, value: AnnotatedValue, module: ModuleSource) -> bool:
        """
        :param value: A value with a :class:`ConceptName`.
        :param module: The module declaring it.
        :return: Whether a class of the repository has that name and is not made from
            the value.
        """
        definition = module.class_index.classes_by_words.get((value.name,))
        if definition is None:
            return False
        is_made_from_it = value.owner is not None and (
            value.owner is definition or definition in value.owner.ancestors
        )
        is_handed_to_it = any(
            isinstance(node, ast.Name) and node.id == definition.node.name
            for statement in value.scope
            for call in ast.walk(statement)
            if isinstance(call, ast.Call)
            for node in ast.walk(call)
        )
        return not is_made_from_it and not is_handed_to_it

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
