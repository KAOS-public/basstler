"""
Finds names that spell a word by a few of its letters.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.locations import CodeRulesPackageLocation
from basstler.code_rules.module_source import ClassSource, FunctionSource, ModuleSource
from basstler.code_rules.source_checker import SourceChecker
from basstler.text_file import TextFile

# %% the check


@dataclass(frozen=True, kw_only=True)
class AbbreviatedNameChecker(SourceChecker):
    """
    Reports each function, class, field, parameter and variable outside the tests that
    has a word of :attr:`full_words` in its name, once in the scope that chooses it.

    A name a base class may have chosen is left alone, and so are the parameters
    collecting the remaining arguments.
    """

    @classproperty
    def full_words(cls) -> Mapping[str, str]:
        """
        The words each abbreviation stands for, joined by underscores.
        """
        return json.loads(TextFile(path=CodeRulesPackageLocation.ABBREVIATIONS).read())

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        full_words = self.full_words
        for identifier, node in self.names_chosen(module=module):
            words = IdentifierWords.split(identifier=identifier)
            if full_words.keys().isdisjoint(words):
                continue
            yield CodeRuleViolation(
                path=module.path,
                first_line=node.lineno,
                last_line=node.lineno,
                description=f"`{identifier}` abbreviates "
                + ", ".join(
                    f"`{full_words[word]}` as `{word}`"
                    for word in words
                    if word in full_words
                )
                + "; spell it out",
            )

    def names_chosen(self, *, module: ModuleSource) -> Iterator[tuple[str, ast.AST]]:
        """
        :param module: A module.
        :return: Each name it chooses, and where it first does so in its scope.
        """
        yield from self.variables(statements=module.tree.body)
        for definition in module.classes:
            yield definition.node.name, definition.node
            yield from self.fields_chosen(definition=definition)
        for function in module.functions:
            if function.signature_is_its_own:
                yield function.name, function.node
                yield from self.parameters_chosen(function=function)
            taken = {parameter.arg for parameter in function.parameters}
            for name, node in self.variables(statements=function.node.body):
                if name not in taken:
                    yield name, node

    @staticmethod
    def fields_chosen(*, definition: ClassSource) -> Iterator[tuple[str, ast.AST]]:
        """
        :param definition: A class.
        :return: The name of each field its body declares, unless a base may have.
        """
        if not definition.is_resolved:
            return
        for statement in definition.node.body:
            if isinstance(statement, ast.AnnAssign | ast.Assign):
                for name in ModuleSource.bound_names(statements=[statement]):
                    if not definition.inherits(member_name=name):
                        yield name, statement

    @staticmethod
    def parameters_chosen(*, function: FunctionSource) -> Iterator[tuple[str, ast.AST]]:
        """
        :param function: A function whose signature is its own.
        :return: The name of each parameter, but the instance and the collecting ones.
        """
        arguments = function.node.args
        for parameter in function.parameters:
            if parameter not in (
                arguments.vararg,
                arguments.kwarg,
                function.bound_parameter,
            ):
                yield parameter.arg, parameter

    @staticmethod
    def variables(*, statements: list[ast.stmt]) -> Iterator[tuple[str, ast.AST]]:
        """
        :param statements: The body of a module or function.
        :return: Each variable they assign, where it is first assigned, without those of
            the functions and classes defined in it.
        """
        found: dict[str, ast.AST] = {}
        waiting: list[ast.AST] = list(reversed(statements))
        while waiting:
            node = waiting.pop()
            if isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda
            ):
                continue
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                found.setdefault(node.id, node)
            if isinstance(node, ast.ExceptHandler) and node.name is not None:
                found.setdefault(node.name, node)
            waiting.extend(reversed(list(ast.iter_child_nodes(node))))
        yield from found.items()
