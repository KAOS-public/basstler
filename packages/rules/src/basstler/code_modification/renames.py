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
    AppliedAction,
    NodeReplacement,
    NodeReplacements,
)
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.specification import Specification
from basstler.code_modification.syntax import ExpressionSyntax, NameText
from basstler.regular_expression import RegularExpression

EXPORTED_NAMES = "__all__"
"""
The variable listing the names a module exports, each as a string.
"""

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
    One piece of text that mentions the symbol being renamed as a whole word.
    """

    node: libcst.Comment | libcst.SimpleString | libcst.FormattedStringText
    """
    The comment, the string literal such as a docstring, or the text between the fields
    of a formatted string, holding the mention.
    """


# %% the rename


@dataclass(frozen=True, kw_only=True)
class SymbolRename(Action[libcst.Module]):
    """
    Renames a symbol wherever a module names it.

    A string in ``__all__`` names it too; other text that only mentions the old name,
    such as a docstring, is left as it is.

    .. warning::
        Every name spelled :attr:`old_name` is renamed, whatever it refers to: a local
        variable, a keyword argument or another class's method of that name too.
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

    def __post_init__(self) -> None:
        """
        :raises InvalidPythonNameError: If one of the names is no identifier.
        """
        NameText(text=self.old_name).require_identifier()
        NameText(text=self.new_name).require_identifier()

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        module = PositionedModule(module=target)
        texts = (
            self.mentions(module=module)
            if self.include_mentions
            else self.exports(module=module)
        )
        return NodeReplacements(
            replacements=tuple(
                NodeReplacement(
                    location=place.location,
                    original=place.node,
                    replacement=place.node.with_changes(
                        value=self.mention_pattern.sub(self.new_name, place.node.value)
                    ),
                )
                for place in (*self.occurrences(module=module), *texts)
            )
        ).apply(target=target)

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

    def exports(self, *, module: PositionedModule) -> list[MentionOccurrence]:
        """
        :param module: The module to search.
        :return: Every string assigned or added to ``__all__`` in *module* that exports
            :attr:`old_name`.
        """
        exported_names = matchers.Name(value=EXPORTED_NAMES)
        assignment = (
            matchers.Assign(
                targets=[
                    matchers.ZeroOrMore(),
                    matchers.AssignTarget(target=exported_names),
                    matchers.ZeroOrMore(),
                ]
            )
            | matchers.AnnAssign(target=exported_names)
            | matchers.AugAssign(target=exported_names)
        )
        return [
            MentionOccurrence(location=module.positions[string], node=string)
            for statement in matchers.findall(module.module, assignment)
            for string in matchers.findall(statement, matchers.SimpleString())
            if ExpressionSyntax(expression=string).literal_text == self.old_name
        ]

    def mentions(self, *, module: PositionedModule) -> list[MentionOccurrence]:
        """
        :param module: The module to search.
        :return: Every comment and string of *module* that mentions :attr:`old_name`,
            those in ``__all__`` included.
        """
        text = matchers.MatchIfTrue(
            lambda value: self.mention_pattern.search(value) is not None
        )
        return [
            MentionOccurrence(location=module.positions[node], node=node)
            for node in matchers.findall(
                module.module,
                matchers.Comment(value=text)
                | matchers.SimpleString(value=text)
                | matchers.FormattedStringText(value=text),
            )
        ]

    @property
    def mention_pattern(self) -> re.Pattern[str]:
        """
        What a mention of :attr:`old_name` looks like: the identifier, not part of a
        longer one.
        """
        return RegularExpression.whole_word(text=self.old_name).compiled()
