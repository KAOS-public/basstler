"""
Finds names that say how a thing works or when it runs instead of what it is.
"""

from __future__ import annotations

import ast
import functools
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.module_source import FunctionSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker

# %% the words


class MechanismWord(StrEnum):
    """
    The words that name a mechanism, each with what it leaves unsaid.
    """

    PAGED = "paged"
    """
    How a listing is transferred, not what it lists.
    """

    CACHED = "cached"
    """
    When a value is computed, not what the value is.
    """

    WRAPPED = "wrapped"
    """
    That something stands around the thing, not what the thing is.
    """

    WRAPPER = "wrapper"
    """
    That it stands around another thing, not what it adds to it.
    """

    HELPER = "helper"
    """
    That something else calls it, not what it does.
    """

    HELPERS = "helpers"
    """
    That something else calls them, not what they do.
    """

    UTIL = "util"
    """
    That it is of use, which is true of all code.
    """

    UTILS = "utils"
    """
    That they are of use, which is true of all code.
    """


# %% the check


@dataclass(frozen=True)
class MechanismWordNameChecker(SourceChecker):
    """
    Reports each function, class, field and parameter named with a
    :class:`MechanismWord`, unless a base class may have chosen the name.

    A test names the subject it tests, a function wrapping another as
    :func:`functools.wraps` does is named so by convention, and a parameter or field
    named after its type is as good as that type's name.
    """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for function in module.functions:
            if (
                function.signature_is_its_own
                and not function.is_run_by_pytest
                and not function.is_decorated_with(functools.wraps)
            ):
                yield from self.violations_of_signature(function)
        for definition in module.classes:
            name = definition.node.name
            if not name.startswith("Test"):
                yield from self.violations_of(module, definition.node, name)
            for statement in definition.node.body:
                if (
                    isinstance(statement, ast.AnnAssign)
                    and isinstance(statement.target, ast.Name)
                    and definition.is_resolved
                    and not definition.inherits(statement.target.id)
                    and not self.is_named_after_its_type(
                        statement.target.id, statement.annotation
                    )
                ):
                    yield from self.violations_of(
                        module, statement.target, statement.target.id
                    )

    def violations_of_signature(
        self, function: FunctionSource
    ) -> Iterator[CodeRuleViolation]:
        """
        :param function: A function whose signature is its own.
        :return: A violation for its name and for each parameter's, where it says how.
        """
        yield from self.violations_of(function.module, function.node, function.name)
        for parameter in function.parameters:
            if not self.is_named_after_its_type(parameter.arg, parameter.annotation):
                yield from self.violations_of(function.module, parameter, parameter.arg)

    @staticmethod
    def is_named_after_its_type(identifier: str, annotation: ast.expr | None) -> bool:
        """
        :param identifier: The name of a parameter or field.
        :param annotation: Its annotation.
        :return: Whether a class the annotation names is spelled in the same words.
        """
        if annotation is None:
            return False
        words = IdentifierWords.split(identifier)
        return len(words) > 1 and any(
            IdentifierWords.split(node.id) == words
            for node in ast.walk(annotation)
            if isinstance(node, ast.Name)
        )

    @staticmethod
    def violations_of(
        module: ModuleSource,
        node: ast.stmt | ast.expr | ast.arg,
        identifier: str,
    ) -> Iterator[CodeRuleViolation]:
        """
        :param node: What *identifier* names, starting on the line of the name.
        :param identifier: The name.
        :return: One violation where a word of it names a mechanism, else none.
        """
        words = [
            word
            for word in IdentifierWords.split(identifier)
            if word in set(MechanismWord)
        ]
        if words:
            yield CodeRuleViolation(
                module.path,
                node.lineno,
                node.lineno,
                f"`{identifier}` says how or when through "
                f"{', '.join(f'`{word}`' for word in words)}, not what it is; name it "
                f"for what it is or does",
            )
