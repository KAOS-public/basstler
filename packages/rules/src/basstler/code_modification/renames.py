"""
Renaming a symbol everywhere a module names it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import libcst
from libcst import matchers

from basstler.code_modification.actions import (
    Action,
    ActionPlan,
    AppliedAction,
    NodeReplacement,
)
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.regular_expression import RegularExpression

# %% the places


@dataclass(frozen=True, kw_only=True)
class NameOccurrence(Specification):
    """
    One place where a module names the symbol being renamed.
    """

    node: libcst.Name
    """
    The name at that place: an import, a definition, a base class, an annotation, a call
    or an attribute.
    """


@dataclass(frozen=True, kw_only=True)
class MentionOccurrence(Specification):
    """
    One comment or string that mentions the symbol being renamed as a whole word.
    """

    node: libcst.Comment | libcst.SimpleString
    """
    The comment, or the string literal such as a docstring, holding the mention.
    """


# %% the rename


@dataclass(frozen=True, kw_only=True)
class SymbolRename(Action[libcst.Module]):
    """
    Renames a symbol wherever a module names it.

    Text that only mentions the old name, such as a docstring, a comment or a string, is
    left as it is.
    """

    old_name: str
    """
    The identifier being replaced.
    """

    new_name: str
    """
    The identifier that replaces it.
    """

    include_mentions: bool = False
    """
    Whether a comment or a string that mentions :attr:`old_name` as a whole word, such
    as a docstring, names :attr:`new_name` too.
    """

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        module = PositionedModule(module=target)
        replacements = [
            NodeReplacement(
                location=occurrence.location,
                original=occurrence.node,
                replacement=occurrence.node.with_changes(value=self.new_name),
            )
            for occurrence in self.occurrences(module=module)
        ]
        if self.include_mentions:
            replacements += [
                NodeReplacement(
                    location=mention.location,
                    original=mention.node,
                    replacement=mention.node.with_changes(
                        value=self.mention_pattern.sub(
                            self.new_name, mention.node.value
                        )
                    ),
                )
                for mention in self.mentions(module=module)
            ]
        return ActionPlan.from_replacements(replacements=replacements).apply(
            target=target
        )

    def occurrences(self, *, module: PositionedModule) -> list[NameOccurrence]:
        """
        :param module: The module to search.
        :return: Every place *module* names :attr:`old_name`, in source order.
        """
        return [
            NameOccurrence(location=module.positions[name], node=name)
            for name in matchers.findall(
                module.module, matchers.Name(value=self.old_name)
            )
        ]

    def mentions(self, *, module: PositionedModule) -> list[MentionOccurrence]:
        """
        :param module: The module to search.
        :return: Every comment and string of *module* that mentions :attr:`old_name`.
        """
        text = matchers.MatchIfTrue(
            lambda value: self.mention_pattern.search(value) is not None
        )
        return [
            MentionOccurrence(location=module.positions[node], node=node)
            for node in matchers.findall(
                module.module,
                matchers.Comment(value=text) | matchers.SimpleString(value=text),
            )
        ]

    @property
    def mention_pattern(self) -> re.Pattern[str]:
        """
        What a mention of :attr:`old_name` looks like: the identifier, not part of a
        longer one.
        """
        return RegularExpression.whole_word(text=self.old_name).compiled()
