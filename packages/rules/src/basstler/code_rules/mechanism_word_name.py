"""
Finds names that say how a thing works or when it runs instead of what it is.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.module_source import (
    ClassSource,
    FunctionSource,
    ModuleSource,
)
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


CACHE_WORDS = frozenset({"cache", "caches", MechanismWord.CACHED})
"""
The words of a name that make a cache what the thing is, so the names in it may say so.
"""

# %% the check


@dataclass(frozen=True, kw_only=True)
class MechanismWordNameChecker(SourceChecker):
    """
    Reports each function, class, field and parameter outside the tests named with a
    :class:`MechanismWord`, unless something else chose the word.

    What chose it may be a base class, the class or type the name repeats, the cache it
    belongs to, or the convention for a function defined in a decorator.
    """

    @override
    def violations_of_module(
        self, *, module: ModuleSource
    ) -> Iterator[CodeRuleViolation]:
        if module.is_test:
            return
        for function in module.functions:
            if function.signature_is_its_own and not function.is_nested:
                yield from self.violations_of_signature(function=function)
        for definition in module.classes:
            yield from self.violations_of_class(definition=definition)

    def violations_of_class(
        self, *, definition: ClassSource
    ) -> Iterator[CodeRuleViolation]:
        """
        :param definition: A class.
        :return: A violation for its name and for each field's, where it says how.
        """
        module = definition.module
        base_words = {
            word
            for base in definition.node.bases
            for word in IdentifierWords.split(
                identifier=module.text_of(node=base).rpartition(".")[2]
            )
        }
        if base_words.isdisjoint(MechanismWord):
            yield from self.violations_of(
                node=definition.node, identifier=definition.node.name, module=module
            )
        if not definition.is_resolved:
            return
        for field in definition.fields:
            if not definition.inherits(
                member_name=field.name
            ) and not self.is_named_after_its_type(
                identifier=field.name, annotation=field.annotation
            ):
                yield from self.violations_of(
                    node=field.node,
                    identifier=field.name,
                    module=module,
                    owner=definition,
                )

    def violations_of_signature(
        self, *, function: FunctionSource
    ) -> Iterator[CodeRuleViolation]:
        """
        :param function: A function whose signature is its own.
        :return: A violation for its name and for each parameter's, where it says how.
        """
        yield from self.violations_of(
            node=function.node,
            identifier=function.name,
            module=function.module,
            owner=function.owner,
        )
        for parameter in function.parameters:
            is_field = (
                function.name == "__init__"
                and parameter.arg in function.parameters_stored_unchanged
            )
            if not is_field and not self.is_named_after_its_type(
                identifier=parameter.arg, annotation=parameter.annotation
            ):
                yield from self.violations_of(
                    node=parameter,
                    identifier=parameter.arg,
                    module=function.module,
                    owner=function.owner,
                )

    @staticmethod
    def is_named_after_its_type(
        *, identifier: str, annotation: ast.expr | None
    ) -> bool:
        """
        :param identifier: The name of a parameter or field.
        :param annotation: Its annotation.
        :return: Whether a class the annotation names is spelled in the same words.
        """
        if annotation is None:
            return False
        words = IdentifierWords.split(identifier=identifier)
        return len(words) > 1 and any(
            IdentifierWords.split(identifier=node.id) == words
            for node in ast.walk(annotation)
            if isinstance(node, ast.Name)
        )

    @staticmethod
    def repeats_a_class(*, words: tuple[str, ...], module: ModuleSource) -> bool:
        """
        :param words: The words of a name.
        :return: Whether a class of the repository with a shorter name is named in
            them, whose own name is what to change.
        """
        return any(
            words[start:end] in module.class_index.classes_by_words
            and not set(MechanismWord).isdisjoint(words[start:end])
            for start in range(len(words))
            for end in range(start + 1, len(words) + 1)
            if end - start < len(words)
        )

    def violations_of(
        self,
        *,
        node: ast.stmt | ast.expr | ast.arg,
        identifier: str,
        module: ModuleSource,
        owner: ClassSource | None = None,
    ) -> Iterator[CodeRuleViolation]:
        """
        :param node: What *identifier* names, starting on the line of the name.
        :param identifier: The name.
        :param owner: The class whose member it names, ``None`` for no member.
        :return: One violation where a word of it names a mechanism, else none.
        """
        words = tuple(IdentifierWords.split(identifier=identifier))
        surroundings = {
            *IdentifierWords.split(identifier=module.path.stem),
            *(owner.words if owner else ()),
        }
        is_about_a_cache = "property" in words or not CACHE_WORDS.isdisjoint(
            surroundings
        )
        mechanisms = [
            word
            for word in words
            if word in set(MechanismWord)
            and not (word == MechanismWord.CACHED and is_about_a_cache)
        ]
        if mechanisms and not self.repeats_a_class(words=words, module=module):
            yield CodeRuleViolation(
                path=module.path,
                first_line=node.lineno,
                last_line=node.lineno,
                description=f"`{identifier}` says how or when through "
                f"{', '.join(f'`{word}`' for word in mechanisms)}, not what it is; name "
                "it for what it is or does",
            )
