"""
The identifiers a pull request renames throughout, and their application to code and
prose.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from typing import TYPE_CHECKING, Self

from krrood.patterns.called_positionally import called_positionally
from krrood.patterns.interface import Interface

from basstler.old_and_new import OldAndNew
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Separator,
)

if TYPE_CHECKING:
    from basstler.review_triage.member_resolver import MemberResolver
    from basstler.review_triage.rename_sources import RenameSource

# %% one rename


@dataclass(frozen=True, kw_only=True)
class Rename:
    """
    One identifier, or one dotted module path, replaced by another wherever it occurs.
    """

    identifiers: OldAndNew[str]
    """
    The identifier the base commit uses, dotted when it names a module, and the one the
    head commit uses in its place.
    """

    found_by: RenameSource = field(compare=False)
    """
    The rename source that found it; renames that differ only in it are equal.
    """

    is_file_path: bool = False
    """
    Whether both sides are file paths, which never occur inside code.
    """

    def is_rejected_by(self, *, rejected: str) -> bool:
        """
        :param rejected: An old identifier a rename source rejects.
        :return: Whether that rejects this rename.
        """
        return self.identifiers.old == rejected

    def is_repeated_in(self, *, renames: dict[str, Rename]) -> bool:
        """
        :param renames: The renames applied together, by their old identifier.
        :return: Whether another of them already makes this one.
        """
        return False


class Referent(Interface):
    """
    What a name or an attribute refers to.
    """

    @property
    @abstractmethod
    def dotted_path(self) -> str | None:
        """
        The dotted path it is reached by, ``None`` for what has none, such as an instance.
        """

    @abstractmethod
    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        """
        :param attribute_name: The name of an attribute read from this referent.
        :param resolver: Proves what the commit's names refer to.
        :return: What the attribute refers to, an :class:`UnprovenReferent` when it is
            not proven.
        """


@dataclass(frozen=True, kw_only=True)
class UnprovenReferent(Referent):
    """
    What a name or an attribute refers to when the source alone does not prove it.
    """

    @property
    def dotted_path(self) -> None:
        return None

    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        return self


@dataclass(frozen=True, kw_only=True)
class ModuleObject(Referent):
    """
    A module, as a name or an attribute refers to it.
    """

    module: str
    """
    The module's dotted path.
    """

    @property
    def dotted_path(self) -> str:
        return self.module

    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        return resolver.module_attribute_referent(
            module=self.module, attribute_name=attribute_name
        )


@dataclass(frozen=True, kw_only=True)
class ModuleMember(Referent):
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

    @classmethod
    def from_dotted_path(cls, *, dotted_path: str) -> ModuleMember:
        """
        :param dotted_path: The dotted path of a name a module binds at its top level.
        :return: The member.
        """
        module, _, member_name = dotted_path.rpartition(DOTTED_NAME_SEPARATOR)
        return cls(module=module, member_name=member_name)

    @property
    def dotted_path(self) -> str:
        return f"{self.module}{DOTTED_NAME_SEPARATOR}{self.member_name}"

    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        return resolver.attribute_owner(member=self, attribute_name=attribute_name)


@dataclass(frozen=True, kw_only=True)
class ClassAttribute(Referent):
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

    @classmethod
    def from_dotted_path(cls, *, dotted_path: str) -> ClassAttribute:
        """
        :param dotted_path: The dotted path of an attribute of a top-level class.
        :return: The attribute.
        """
        module, class_name, attribute_name = dotted_path.rsplit(
            DOTTED_NAME_SEPARATOR, 2
        )
        return cls(
            owner=ModuleMember(module=module, member_name=class_name),
            attribute_name=attribute_name,
        )

    @property
    def dotted_path(self) -> str:
        return f"{self.owner.dotted_path}{DOTTED_NAME_SEPARATOR}{self.attribute_name}"

    def attribute_referent(
        self, *, attribute_name: str, resolver: MemberResolver
    ) -> Referent:
        return UnprovenReferent()


@dataclass(frozen=True, kw_only=True)
class BindingRename(Rename, ABC):
    """
    A definition given a new name, by its qualified path: it renames only the
    occurrences proven to refer to that definition, never its old name as a word.
    """

    @property
    @abstractmethod
    def definitions(self) -> OldAndNew[Referent]:
        """
        The definition renamed, as the base commit and the head commit name it.
        """

    @property
    def unqualified_names(self) -> OldAndNew[str]:
        """
        The unqualified names the base commit and the head commit give the definition.
        """
        return self.identifiers.apply_to_each(
            function=lambda identifier: identifier.rpartition(DOTTED_NAME_SEPARATOR)[2]
        )

    def is_rejected_by(self, *, rejected: str) -> bool:
        """
        :meth:`Rename.is_rejected_by`, also when the definition's old name is rejected.
        """
        return rejected in (self.identifiers.old, self.unqualified_names.old)

    def is_repeated_in(self, *, renames: dict[str, Rename]) -> bool:
        """
        :meth:`Rename.is_repeated_in`: whether the definition's old name is renamed to
        its new name everywhere.
        """
        word = renames.get(self.unqualified_names.old)
        return word is not None and word.identifiers.new == self.unqualified_names.new


@dataclass(frozen=True, kw_only=True)
class MemberRename(BindingRename):
    """
    A module's top-level definition given a new name.
    """

    @property
    def definitions(self) -> OldAndNew[ModuleMember]:
        return self.identifiers.apply_to_each(
            function=lambda identifier: ModuleMember.from_dotted_path(
                dotted_path=identifier
            )
        )

    @property
    def respelled_import(self) -> Rename | None:
        """
        For a definition also moved to another module, the rename of its import once its
        name there is the new one; ``None`` for one renamed in place.
        """
        definitions = self.definitions
        if definitions.new.module == definitions.old.module:
            return None
        renamed_in_place = replace(
            definitions.old, member_name=definitions.new.member_name
        )
        return Rename(
            identifiers=replace(self.identifiers, old=renamed_in_place.dotted_path),
            found_by=self.found_by,
        )

    def is_repeated_in(self, *, renames: dict[str, Rename]) -> bool:
        """
        :meth:`BindingRename.is_repeated_in`, unless the definition also moves to
        another module, which no rename of its bare name says.
        """
        return self.respelled_import is None and super().is_repeated_in(renames=renames)


@dataclass(frozen=True, kw_only=True)
class ClassAttributeRename(BindingRename, ABC):
    """
    A method or attribute of a module's top-level class given a new dotted path.
    """

    @property
    def definitions(self) -> OldAndNew[ClassAttribute]:
        return self.identifiers.apply_to_each(
            function=lambda identifier: ClassAttribute.from_dotted_path(
                dotted_path=identifier
            )
        )

    @classmethod
    def from_attributes(
        cls, *, attributes: OldAndNew[ClassAttribute], found_by: RenameSource
    ) -> Self:
        """
        :param attributes: The attribute as the base commit and the head commit define
            it.
        :param found_by: The rename source finding it.
        :return: The rename of the attribute.
        """
        return cls(
            identifiers=attributes.apply_to_each(
                function=lambda attribute: attribute.dotted_path
            ),
            found_by=found_by,
        )


@dataclass(frozen=True, kw_only=True)
class AttributeRename(ClassAttributeRename):
    """
    A method or attribute of a module's top-level class given a new name.
    """


@dataclass(frozen=True, kw_only=True)
class AttributeMove(ClassAttributeRename):
    """
    A class attribute moved, under its own name, into another top-level class: what
    reads it from its old class reads it from the new one instead.
    """

    @property
    def prose_rename(self) -> Rename:
        """
        The attribute read from its class's name, as prose writes it.
        """
        return Rename(
            identifiers=self.definitions.apply_to_each(
                function=lambda attribute: (
                    f"{attribute.owner.member_name}{DOTTED_NAME_SEPARATOR}"
                    f"{attribute.attribute_name}"
                )
            ),
            found_by=self.found_by,
        )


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

    renamed_identifiers: dict[str, str] = field(
        default_factory=dict, compare=False, repr=False
    )
    """
    :meth:`renamed_identifier` of each identifier asked for so far.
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
            for rejected in decision.rejected:
                renames = {
                    old: rename
                    for old, rename in renames.items()
                    if not rename.is_rejected_by(rejected=rejected)
                }
            renames |= {rename.identifiers.old: rename for rename in decision.accepted}
        return cls(
            renames=tuple(
                renames[old]
                for old in sorted(renames)
                if not renames[old].is_repeated_in(renames=renames)
            )
        )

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
        return {
            rename.identifiers.old: rename.identifiers.new for rename in self.renames
        }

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
                    self.renames,
                    key=lambda rename: len(rename.identifiers.old),
                    reverse=True,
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
            return RegularExpression.whole_word(text=rename.identifiers.old)
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/.-")
            ),
            rename.identifiers.old,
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
                    rename.identifiers.old
                    for rename in self.renames
                    if DOTTED_NAME_SEPARATOR in rename.identifiers.old
                    and not rename.is_file_path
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
        if identifier in self.renamed_identifiers:
            return self.renamed_identifiers[identifier]
        prefix, rest = "", identifier
        for module in self.renamed_modules:
            if identifier == module or identifier.startswith(
                module + DOTTED_NAME_SEPARATOR
            ):
                prefix = self.replacements[module]
                rest = identifier.removeprefix(module)
                break
        renamed = prefix + DOTTED_NAME_SEPARATOR.join(
            self.replacements.get(component, component)
            for component in rest.split(DOTTED_NAME_SEPARATOR)
        )
        self.renamed_identifiers[identifier] = renamed
        return renamed

    def original_identifier(self, *, identifier: str) -> str:
        """
        :param identifier: A name the head commit uses.
        :return: The name the base commit used in its place.
        """
        return next(
            (
                rename.identifiers.old
                for rename in self.renames
                if rename.identifiers.new == identifier
            ),
            identifier,
        )

    def original_identifiers(self, *, identifier: str) -> frozenset[str]:
        """
        :param identifier: A name the head commit uses.
        :return: Every name the base commit may have used in its place.
        """
        return frozenset(
            reading.original_identifier(identifier=identifier)
            for reading in self.original_name_readings
        )

    @cached_property
    def original_name_readings(self) -> tuple[RenameMap, ...]:
        """
        The maps under which :meth:`original_identifier` gives each name the base commit
        may have used: this one, and those also mapping the new name of a renamed member
        back, one for each of the members given the same name.
        """
        renames_by_new_name: dict[str, dict[str, Rename]] = {}
        for rename in self.binding_renames:
            names = rename.unqualified_names
            renames_by_new_name.setdefault(names.new, {})[names.old] = Rename(
                identifiers=names, found_by=rename.found_by
            )
        candidates = [tuple(found.values()) for found in renames_by_new_name.values()]
        return (
            self,
            *(
                RenameMap(
                    renames=(
                        *self.renames,
                        *(found[min(number, len(found) - 1)] for found in candidates),
                    )
                )
                for number in range(max(map(len, candidates), default=0))
            ),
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
    Identifier substitutions seen in a pull request's diff, with how often each was seen.
    """

    replacements: dict[str, Counter[str]] = field(default_factory=dict)
    """
    How often each old identifier was seen replaced by each new identifier.
    """

    def add(self, *, identifiers: OldAndNew[str]) -> None:
        """
        Record that the old identifier was replaced by the new one at one place.

        :param identifiers: The identifier in the base version and the one in its place
            in the head version.
        """
        self.replacements.setdefault(identifiers.old, Counter())[identifiers.new] += 1

    def consistent(self) -> dict[str, str]:
        """
        :return: The replacement of each old identifier only ever replaced by one.
        """
        return {
            old: next(iter(news))
            for old, news in self.replacements.items()
            if len(news) == 1
        }

    def dominant_pairs(
        self, *, identifiers: OldAndNew[frozenset[str]]
    ) -> dict[str, str]:
        """
        :param identifiers: Old identifiers and new ones.
        :return: The new identifier of each old one, where of these each is the
            other's most frequent counterpart and no other ties with it.
        """
        counts = {
            (old, new): count
            for old in identifiers.old
            for new, count in self.replacements.get(old, Counter()).items()
            if new in identifiers.new
        }
        best_news = self.most_frequent(
            counterparts={
                old: {new: k for (o, new), k in counts.items() if o == old}
                for old in identifiers.old
            }
        )
        best_olds = self.most_frequent(
            counterparts={
                new: {old: k for (old, n), k in counts.items() if n == new}
                for new in identifiers.new
            }
        )
        return {old: new for old, new in best_news.items() if best_olds.get(new) == old}

    @staticmethod
    def most_frequent(*, counterparts: dict[str, dict[str, int]]) -> dict[str, str]:
        """
        :param counterparts: How often each identifier was paired with each other.
        :return: The counterpart each identifier was paired with more often than with
            any other.
        """
        found = {}
        for identifier, counts in counterparts.items():
            ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
            if ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]):
                found[identifier] = ranked[0][0]
        return found
