"""
The rule that a field several classes share is declared once.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

from krrood.entity_query_language.factories import (
    an,
    count,
    entity,
    in_,
    not_,
    set_of,
    variable,
)

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import Attribute, ClassDefinition
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import CrossFileRule, Hit, HitPlace

MIXIN_PREFIX = "Has"
"""
How the name of a mixin that only adds one field starts.
"""


@dataclass(frozen=True)
class SharedField:
    """
    What the declarations of one field in several classes have in common.
    """

    name: str
    """
    The field's name.
    """

    type_text: str
    """
    Its annotation, as written.
    """

    types: tuple[str, ...]
    """
    What each name in the annotation refers to.
    """


@dataclass(frozen=True)
class FieldDeclaration:
    """
    A field as one class declares it.
    """

    owner: ClassDefinition
    """
    The class.
    """

    attribute: Attribute
    """
    The field.
    """

    is_only_member: bool
    """
    Whether the class holds nothing else, inherited members included.
    """

    @cached_property
    def shared(self) -> SharedField:
        """
        Its name and type.
        """
        declared = self.attribute.declared_type
        return SharedField(
            self.attribute.name,
            declared.text or "",
            tuple(reference.definition for reference in declared.references),
        )

    @cached_property
    def meaning(self) -> str:
        """
        Its documentation without case, line breaks and full stops, empty when it has
        none.
        """
        text = (self.attribute.docstring or "").lower().replace(".", " ")
        return " ".join(text.split())

    @cached_property
    def shared_meaning(self) -> tuple[SharedField, str]:
        """
        What two declarations of one field agree on.
        """
        return self.shared, self.meaning

    @property
    def is_mixin(self) -> bool:
        """
        Whether the class is a mixin that only adds the field.
        """
        return self.is_only_member and self.owner.name.startswith(MIXIN_PREFIX)


@dataclass(frozen=True)
class RepeatedField:
    """
    One field that several classes declare each for itself.
    """

    declarations: tuple[FieldDeclaration, ...]
    """
    The declarations, but for that of an existing mixin.
    """

    mixin: FieldDeclaration | None = None
    """
    The declaration of the mixin the classes could inherit, ``None`` without one.
    """

    @property
    def field(self) -> SharedField:
        """
        The field.
        """
        return self.declarations[0].shared


class RepeatedFieldRule(CrossFileRule[FieldDeclaration, RepeatedField]):
    """
    Finds a field that classes unrelated in it declare alike: by the same name, type and
    documentation, or by the name and type of a mixin made for it.
    """

    @classproperty
    def name(cls) -> str:
        return "repeated-field"

    @classproperty
    def statement(cls) -> str:
        return (
            "A field that means the same thing in several classes is declared once, in "
            "a mixin or base those classes inherit (a mixin that only adds one field "
            "is named `Has<Field>`), never redeclared in each."
        )

    def records(self, code: RepositoryCode) -> list[FieldDeclaration]:
        hierarchy = code.hierarchy
        return [
            FieldDeclaration(
                definition,
                attribute,
                len(hierarchy.fields(definition)) == 1
                and definition.place not in hierarchy.methods,
            )
            for definition in code.classes
            if hierarchy.is_dataclass(definition)
            for attribute in hierarchy.own_fields(definition)
            if not any(
                hierarchy.declared_attribute(base, attribute.name)
                for base in hierarchy.lineage(definition).classes[1:]
            )
        ]

    def found_in_python(
        self, records: Sequence[FieldDeclaration]
    ) -> list[RepeatedField]:
        mixins = {one.shared: one for one in records if one.is_mixin}
        groups: dict[object, list[FieldDeclaration]] = {}
        for one in records:
            if one.shared in mixins:
                if not one.is_mixin:
                    groups.setdefault(one.shared, []).append(one)
            elif one.meaning:
                groups.setdefault(one.shared_meaning, []).append(one)
        return [
            RepeatedField(tuple(group), mixins.get(group[0].shared))
            for group in groups.values()
            if len(group) > 1 or group[0].shared in mixins
        ]

    def found_by_query(
        self, records: Sequence[FieldDeclaration]
    ) -> list[RepeatedField]:
        mixin = variable(FieldDeclaration, domain=records)
        one = variable(FieldDeclaration, domain=records)
        beside_mixins = an(
            set_of(mixin, one).where(
                mixin.is_mixin,
                not_(one.is_mixin),
                one.shared == mixin.shared,
            )
        )
        by_mixin: dict[SharedField, list[FieldDeclaration]] = {}
        mixins: dict[SharedField, FieldDeclaration] = {}
        for row in beside_mixins.evaluate():
            by_mixin.setdefault(row[one].shared, []).append(row[one])
            mixins[row[one].shared] = row[mixin]
        declared = variable(FieldDeclaration, domain=records)
        number = count(declared)
        repeated = an(
            set_of(declared.shared, declared.meaning, number)
            .where(declared.meaning != "")
            .grouped_by(declared.shared, declared.meaning)
            .having(number > 1)
        )
        meanings = {
            (row[declared.shared], row[declared.meaning]) for row in repeated.evaluate()
        }
        member = variable(FieldDeclaration, domain=records)
        members = an(entity(member).where(in_(member.shared_meaning, meanings)))
        by_meaning: dict[object, list[FieldDeclaration]] = {}
        for one_member in members.evaluate():
            if one_member.shared not in mixins:
                by_meaning.setdefault(one_member.shared_meaning, []).append(one_member)
        return [
            *(
                RepeatedField(tuple(group), mixins[shared])
                for shared, group in by_mixin.items()
            ),
            *(RepeatedField(tuple(group)) for group in by_meaning.values()),
        ]

    def hit(self, found: RepeatedField) -> Hit:
        described = f"{found.field.name}: {found.field.type_text}"
        advice = (
            f"`{found.mixin.owner.qualified_name}` already declares it"
            if found.mixin
            else "no class they share declares it"
        )
        places = tuple(
            HitPlace(
                one.owner.file,
                one.attribute.lines,
                f"{one.owner.qualified_name}.{one.attribute.name}",
            )
            for one in found.declarations
        )
        return Hit(
            described,
            f"{len(places)} classes declare `{described}` themselves; {advice}",
            tuple(sorted(places, key=lambda one: (one.file, one.lines.first))),
        )
