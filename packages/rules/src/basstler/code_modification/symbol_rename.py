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
from basstler.code_modification.patterns import Occurrence
from basstler.code_modification.positions import PositionedModule
from basstler.old_and_new import OldAndNew
from basstler.regular_expression import RegularExpression


@dataclass(frozen=True, kw_only=True)
class SymbolRename(Action[libcst.Module]):
    """
    Renames a symbol wherever a module names it: in an import, a definition, a base
    class, an annotation, a call or an attribute.

    .. note:: Every name spelled alike is renamed, whatever it refers to.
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
    Whether comments and strings, docstrings included, that mention the old name as a
    whole word name the new one too.
    """

    def apply(self, *, target: libcst.Module) -> AppliedAction[libcst.Module]:
        module = PositionedModule(module=target)
        new_texts = [
            (occurrence, self.new_name)
            for occurrence in self.occurrences(module=module)
        ]
        if self.include_mentions:
            new_texts += [
                (mention, self.mention_pattern.sub(self.new_name, mention.node.value))
                for mention in self.mentions(module=module)
            ]
        return NodeReplacements(
            replacements=tuple(
                NodeReplacement(
                    location=occurrence.location,
                    nodes=OldAndNew(
                        old=occurrence.node,
                        new=occurrence.node.with_changes(value=new_text),
                    ),
                )
                for occurrence, new_text in new_texts
            )
        ).apply(target=target)

    def occurrences(self, *, module: PositionedModule) -> list[Occurrence]:
        """
        :param module: The module to search.
        :return: Every name of *module* spelled :attr:`old_name`, in source order.
        """
        return [
            Occurrence(node=name, location=module.positions[name])
            for name in matchers.findall(
                module.module, matchers.Name(value=self.old_name)
            )
        ]

    @property
    def mention_pattern(self) -> re.Pattern[str]:
        """
        Matches :attr:`old_name` where it is not part of a longer identifier.
        """
        return RegularExpression.whole_word(text=self.old_name).compiled()

    def mentions(self, *, module: PositionedModule) -> list[Occurrence]:
        """
        :param module: The module to search.
        :return: Every comment and string of *module* that mentions :attr:`old_name`, in
            source order; the text of an f-string is left out.
        """
        return [
            Occurrence(node=text, location=module.positions[text])
            for text in matchers.findall(
                module.module, matchers.Comment() | matchers.SimpleString()
            )
            if self.mention_pattern.search(text.value)
        ]
