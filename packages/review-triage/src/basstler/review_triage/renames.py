"""
The identifiers a pull request renames throughout, and their application to code and
prose.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property
from enum import StrEnum
from typing import TYPE_CHECKING

from krrood.patterns.called_positionally import called_positionally

from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)

if TYPE_CHECKING:
    from basstler.review_triage.rename_sources import RenameSource

# %% one rename


@dataclass(frozen=True, kw_only=True)
class Rename:
    """
    One identifier, or one dotted module path, replaced by another wherever it occurs.
    """

    old: str
    """
    The identifier the base commit uses, dotted when it names a module.
    """

    new: str
    """
    The identifier the head commit uses in its place.
    """

    found_by: RenameSource = field(compare=False)
    """
    The rename source that found it; renames that differ only in it are equal.
    """

    is_file_path: bool = False
    """
    Whether both sides are file paths, which never occur inside code.
    """


@dataclass(frozen=True, kw_only=True)
class ModuleMember:
    """
    A name a module binds at its top level, such as a class it defines.
    """

    module: str
    """
    The module's dotted path.
    """

    member_name: str
    """
    The name the module binds.
    """


@dataclass(frozen=True, kw_only=True)
class ClassAttribute:
    """
    A method or attribute a module's top-level class defines.
    """

    owner: ModuleMember
    """
    The class defining it.
    """

    attribute_name: str
    """
    The attribute's name.
    """


@dataclass(frozen=True, kw_only=True)
class BindingRename(Rename, ABC):
    """
    A definition given a new name, by its qualified path: it renames only the
    occurrences proven to refer to that definition, never its old name as a word.
    """

    @property
    @abstractmethod
    def definition(self) -> ModuleMember | ClassAttribute:
        """
        The definition renamed, as the base commit names it.
        """

    @property
    def old_name(self) -> str:
        """
        The unqualified name the base commit gives the definition.
        """
        return self.old.rpartition(DOTTED_NAME_SEPARATOR)[2]

    @property
    def new_name(self) -> str:
        """
        The unqualified name the head commit gives the definition.
        """
        return self.new.rpartition(DOTTED_NAME_SEPARATOR)[2]

    def is_rejected_by(self, *, rejected: str) -> bool:
        """
        :meth:`Rename.is_rejected_by`, also when the definition's old name is rejected.
        """
        return rejected in (self.old, self.old_name)

    def is_repeated_in(self, *, renames: dict[str, Rename]) -> bool:
        """
        :meth:`Rename.is_repeated_in`: whether the definition's old name is renamed to
        its new name everywhere.
        """
        word = renames.get(self.old_name)
        return word is not None and word.new == self.new_name


@dataclass(frozen=True, kw_only=True)
class RenameDecisions:
    """
    What one rename source decides: renames it accepts and old identifiers it rejects.
    """

    accepted: tuple[Rename, ...] = ()
    """
    The renames the source finds.
    """

    rejected: frozenset[str] = frozenset()
    """
    Old identifiers whose rename, found by an earlier source, is not a rename.
    """


# %% every rename of a pull request

DOTTED_NAME_SEPARATOR = "."
"""
What separates the components of a dotted module or attribute path.
"""


@dataclass(frozen=True, kw_only=True)
class DottedPath:
    """
    The dotted path of a module, or of a definition within its module.
    """

    names: tuple[str, ...]
    """
    The names along the path, the outermost first.
    """

    @classmethod
    def parse(cls, *, text: str) -> DottedPath:
        """
        :param text: The path as Python writes it.
        :return: The path.
        """
        return cls(names=tuple(text.split(DOTTED_NAME_SEPARATOR)))

    @property
    def text(self) -> str:
        """
        The path as Python writes it.
        """
        return DOTTED_NAME_SEPARATOR.join(self.names)

    @property
    def parent(self) -> DottedPath:
        """
        The path of what defines the last name.
        """
        return DottedPath(names=self.names[:-1])

    def member(self, *, name: str) -> DottedPath:
        """
        :param name: A name defined in what this path leads to.
        :return: The path of that name.
        """
        return DottedPath(names=(*self.names, name))


class ImportLineGroup(StrEnum):
    """
    The parts of an import statement's start in prose, read back from its match.
    """

    LEAD = "lead"
    """
    The indentation and the ``from`` keyword with the blanks after it.
    """

    MODULE = "module"
    """
    The dotted path of the module imported from.
    """

    MIDDLE = "middle"
    """
    The ``import`` keyword with the blanks around it.
    """

    NAME = "name"
    """
    The first name imported.
    """


@dataclass(frozen=True, kw_only=True)
class RenameMap:
    """
    The renames applied together, each identifier mapped to at most one replacement.
    """

    renames: tuple[Rename, ...] = ()
    """
    The renames, ordered by their old identifier.
    """

    @classmethod
    def from_decisions(cls, *, decisions: Iterable[RenameDecisions]) -> RenameMap:
        """
        :param decisions: The decisions of each rename source, a later source's
            outranking an earlier one's.
        :return: The renames left once every decision is applied.
        """
        renames: dict[str, Rename] = {}
        for decision in decisions:
            for old in decision.rejected:
                renames.pop(old, None)
            renames |= {rename.old: rename for rename in decision.accepted}
        return cls(renames=tuple(renames[old] for old in sorted(renames)))

    @cached_property
    def identifier_renames(self) -> tuple[Rename, ...]:
        """
        The renames of identifiers and module paths, those of file paths left out.
        """
        return tuple(rename for rename in self.renames if not rename.is_file_path)

    @cached_property
    def binding_renames(self) -> tuple[BindingRename, ...]:
        """
        The renames of definitions, which rename only what refers to them.
        """
        return tuple(
            rename for rename in self.renames if isinstance(rename, BindingRename)
        )

    @cached_property
    def replacements(self) -> dict[str, str]:
        """
        The new identifier of each old one.
        """
        return {rename.old: rename.new for rename in self.renames}

    @cached_property
    def old_identifiers(self) -> RegularExpression | None:
        """
        Any old identifier as a whole word, longest first, ``None`` when there are no
        renames.
        """
        if not self.renames:
            return None
        return RegularExpression.either(
            *(
                self.whole_word_pattern(rename=rename)
                for rename in sorted(
                    self.renames, key=lambda rename: len(rename.old), reverse=True
                )
            )
        )

    @cached_property
    def word_pattern(self) -> re.Pattern[str] | None:
        """
        Matches :attr:`old_identifiers`, ``None`` when there are no renames.
        """
        return None if self.old_identifiers is None else self.old_identifiers.compiled()

    @staticmethod
    def whole_word_pattern(*, rename: Rename) -> RegularExpression:
        """
        :param rename: A rename.
        :return: What matches its old side only where it stands whole; a file path
            never as the end of a longer path.
        """
        if not rename.is_file_path:
            return RegularExpression.whole_word(text=rename.old)
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/.-")
            ),
            rename.old,
            RegularExpression.negative_lookahead(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/-")
            ),
        )

    @cached_property
    def renamed_modules(self) -> tuple[str, ...]:
        """
        The old dotted module paths, longest first.
        """
        return tuple(
            sorted(
                (
                    rename.old
                    for rename in self.renames
                    if DOTTED_NAME_SEPARATOR in rename.old and not rename.is_file_path
                ),
                key=len,
                reverse=True,
            )
        )

    def renamed_identifier(self, *, identifier: str) -> str:
        """
        :param identifier: A name, or a dotted path of names.
        :return: It with its longest renamed module prefix replaced, then every
            other component that is renamed.
        """
        prefix = ""
        for module in self.renamed_modules:
            if identifier == module or identifier.startswith(
                module + DOTTED_NAME_SEPARATOR
            ):
                prefix = self.replacements[module]
                identifier = identifier.removeprefix(module)
                break
        return prefix + DOTTED_NAME_SEPARATOR.join(
            self.replacements.get(component, component)
            for component in identifier.split(DOTTED_NAME_SEPARATOR)
        )

    def identifier_renamed(self, *, identifier: str) -> str:
        """
        :param identifier: A name, or a dotted path of names.
        :return: :meth:`renamed_identifier`, worked out anew.
        """
        prefix = ""
        for module in self.renamed_modules:
            if identifier == module or identifier.startswith(
                module + DOTTED_NAME_SEPARATOR
            ):
                prefix = self.replacements[module]
                identifier = identifier.removeprefix(module)
                break
        return prefix + DOTTED_NAME_SEPARATOR.join(
            self.replacements.get(component, component)
            for component in identifier.split(DOTTED_NAME_SEPARATOR)
        )

    def original_identifier(self, *, identifier: str) -> str:
        """
        :param identifier: A name the head commit uses.
        :return: The name the base commit used in its place.
        """
        return next(
            (rename.old for rename in self.renames if rename.new == identifier),
            identifier,
        )

    @cached_property
    def prose_pattern(self) -> re.Pattern[str] | None:
        """
        Matches an import statement's start or an old identifier as a whole word,
        ``None`` when there are no renames.
        """
        if self.old_identifiers is None:
            return None
        return RegularExpression.either(
            self.import_line_pattern(), self.old_identifiers
        ).compiled()

    @classmethod
    def import_line_pattern(cls) -> RegularExpression:
        """
        :return: Matches the start of an import statement in prose, such as a
            documentation code block, up to the first name it imports.
        """
        blanks = CharacterSet.any_of(Separator.SPACE_OR_TAB)
        return RegularExpression.sequence(
            Anchor.LINE_START,
            RegularExpression.sequence(
                blanks.zero_or_more(), "from", blanks.one_or_more()
            ).captured_as(group=ImportLineGroup.LEAD),
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, DOTTED_NAME_SEPARATOR)
            .one_or_more()
            .captured_as(group=ImportLineGroup.MODULE),
            RegularExpression.sequence(
                blanks.one_or_more(), "import", blanks.one_or_more()
            ).captured_as(group=ImportLineGroup.MIDDLE),
            CharacterClass.WORD_CHARACTER.one_or_more().captured_as(
                group=ImportLineGroup.NAME
            ),
        )

    def renamed_prose(self, *, text: str) -> str:
        """
        :param text: Prose, such as a docstring, a comment or a documentation file.
        :return: It with every old identifier occurring as a whole word replaced, and
            the module and first name of every import statement following the renames.
        """
        if self.prose_pattern is None:
            return text
        return self.prose_pattern.sub(self.renamed_match, text)

    @called_positionally
    def renamed_match(self, match: re.Match[str]) -> str:
        """
        :param match: An import statement's start or an old identifier in prose.
        :return: What replaces it.
        """
        if match[ImportLineGroup.MODULE] is None:
            return self.replacements[match.group()]
        module, _, name = self.renamed_identifier(
            identifier=f"{match[ImportLineGroup.MODULE]}{DOTTED_NAME_SEPARATOR}"
            f"{match[ImportLineGroup.NAME]}"
        ).rpartition(DOTTED_NAME_SEPARATOR)
        return (
            f"{match[ImportLineGroup.LEAD]}{module}"
            f"{match[ImportLineGroup.MIDDLE]}{name}"
        )


# %% candidate renames found in a diff


@dataclass(kw_only=True)
class RenameCandidates:
    """
    Identifier substitutions seen in a pull request's diff, kept only while every one
    of them replaces an identifier by the same new identifier.
    """

    replacements: dict[str, set[str]] = field(default_factory=dict)
    """
    Every new identifier each old identifier was seen replaced by.
    """

    def add(self, *, old: str, new: str) -> None:
        """
        Record that *old* was replaced by *new* at one place.

        :param old: The identifier in the base version.
        :param new: The identifier in its place in the head version.
        """
        self.replacements.setdefault(old, set()).add(new)

    def consistent(self) -> dict[str, str]:
        """
        :return: The replacement of each old identifier only ever replaced by one.
        """
        return {
            old: next(iter(news))
            for old, news in self.replacements.items()
            if len(news) == 1
        }
