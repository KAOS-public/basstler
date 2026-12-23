"""
The classes of a repository, by what each inherits.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from basstler.code_catalogue.definitions import (
    Attribute,
    AttributePlace,
    ClassDefinition,
    FunctionDefinition,
    StaticTruth,
)
from basstler.code_catalogue.references import DefinitionPlace

BASES_WITHOUT_MEMBERS = frozenset(
    {"builtins.object", "abc.ABC", "typing.Generic", "typing.Protocol"}
)
"""
The classes outside a repository that add no member of their own to a subclass.
"""

PYTHON_MODULES = frozenset({"builtins", "enum", "typing"})
"""
The modules of Python whose classes share no method name with a class of a repository
that inherits from them.
"""

FIELD_TRANSFORM = "typing.dataclass_transform"
"""
The decorator saying that every subclass of a class is a dataclass.
"""

VALIDATED_MODEL = "basstler.json_model.ValidatedJSONModel"
"""
The class of basstler that makes every subclass a frozen dataclass.
"""


@dataclass(frozen=True)
class Lineage:
    """
    A class with everything it inherits from, in the order Python looks members up.
    """

    classes: tuple[ClassDefinition, ...]
    """
    The class itself, then its bases in the repository.
    """

    outside: tuple[str, ...] = ()
    """
    The bases the repository does not define, by the path each is imported by or, when
    the source does not decide it, as written.
    """

    @property
    def is_known(self) -> bool:
        """
        Whether nothing outside the repository may add a member.
        """
        return BASES_WITHOUT_MEMBERS.issuperset(self.outside)


@dataclass(frozen=True)
class ClassHierarchy:
    """
    The inheritance between the classes of one commit.
    """

    classes: tuple[ClassDefinition, ...]
    """
    The commit's classes.
    """

    functions: tuple[FunctionDefinition, ...]
    """
    The commit's functions and methods.
    """

    lineages: dict[DefinitionPlace, Lineage] = field(default_factory=dict)
    """
    The lineages worked out so far.
    """

    @cached_property
    def by_place(self) -> Mapping[DefinitionPlace, ClassDefinition]:
        """
        Every class, by its name and file.
        """
        return {definition.place: definition for definition in self.classes}

    @cached_property
    def methods(self) -> Mapping[DefinitionPlace, Mapping[str, FunctionDefinition]]:
        """
        The methods of each class by name, the last definition of a name holding.
        """
        methods: dict[DefinitionPlace, dict[str, FunctionDefinition]] = {}
        for function in self.functions:
            owner = DefinitionPlace(function.owner or "", function.file)
            methods.setdefault(owner, {})[function.name] = function
        return methods

    @cached_property
    def subclasses(self) -> Mapping[DefinitionPlace, tuple[ClassDefinition, ...]]:
        """
        Every class inheriting from each, at any depth.
        """
        subclasses: dict[DefinitionPlace, tuple[ClassDefinition, ...]] = {}
        for definition in self.classes:
            for base in self.lineage(definition).classes[1:]:
                subclasses[base.place] = (
                    *subclasses.get(base.place, ()),
                    definition,
                )
        return subclasses

    def lineage(self, definition: ClassDefinition) -> Lineage:
        """
        :param definition: A class of the commit.
        :return: What it inherits from.
        """
        if definition.place not in self.lineages:
            self.lineages[definition.place] = Lineage((definition,))
            self.lineages[definition.place] = self.merged_lineage(definition)
        return self.lineages[definition.place]

    def merged_lineage(self, definition: ClassDefinition) -> Lineage:
        """
        :param definition: A class of the commit.
        :return: Its lineage, a base several of its bases share coming after them all.
        """
        inherited: list[ClassDefinition] = []
        outside: list[str] = []
        for reference in definition.bases:
            base = reference.place and self.by_place.get(reference.place)
            if base is None:
                outside.append(
                    reference.place.qualified_name
                    if reference.place
                    else reference.text
                )
                continue
            lineage = self.lineage(base)
            inherited.extend(lineage.classes)
            outside.extend(lineage.outside)
        kept_last = tuple(
            reversed({one.place: one for one in reversed(inherited)}.values())
        )
        return Lineage((definition, *kept_last), tuple(dict.fromkeys(outside)))

    def method(
        self, definition: ClassDefinition, name: str, skipped: int = 0
    ) -> FunctionDefinition | None:
        """
        :param definition: A class of the commit.
        :param name: A method's name.
        :param skipped: How many classes of the lineage to pass over first.
        :return: The method the class has by that name; ``None`` when it has none, or
            when a base outside the repository may have it.
        """
        for owner in self.lineage(definition).classes[skipped:]:
            found = self.methods.get(owner.place, {}).get(name)
            if found is not None:
                return found
            if self.declared_attribute(
                owner, name
            ) is not None or self.may_inherit_from_outside(owner):
                return None
        return None

    def may_inherit_from_outside(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A class of the commit.
        :return: Whether a base it names itself is defined by another library, so may
            have any member.
        """
        outside = {
            reference.definition
            for reference in definition.bases
            if reference.place not in self.by_place
        }
        return any(
            name.partition(".")[0] not in PYTHON_MODULES
            for name in outside - BASES_WITHOUT_MEMBERS
        )

    def overrides(
        self, definition: ClassDefinition, name: str
    ) -> Iterator[FunctionDefinition]:
        """
        :param definition: A class of the commit.
        :param name: A method's name.
        :return: Each definition of the method in a subclass.
        """
        for subclass in self.subclasses.get(definition.place, ()):
            found = self.methods.get(subclass.place, {}).get(name)
            if found is not None:
                yield found

    # %%% attributes

    @staticmethod
    def declared_attribute(definition: ClassDefinition, name: str) -> Attribute | None:
        """
        :param definition: A class.
        :param name: An attribute's name.
        :return: The attribute the class declares itself.
        """
        return next((one for one in definition.attributes if one.name == name), None)

    def attribute(
        self, definition: ClassDefinition, name: str
    ) -> tuple[ClassDefinition, Attribute] | None:
        """
        :param definition: A class of the commit.
        :param name: An attribute's name.
        :return: The attribute the class has by that name, with the class declaring it.
        """
        for owner in self.lineage(definition).classes:
            found = self.declared_attribute(owner, name)
            if found is not None:
                return owner, found
        return None

    def is_validated_model(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A class of the commit.
        :return: Whether a base makes it a dataclass without a decorator.
        """
        lineage = self.lineage(definition)
        return VALIDATED_MODEL in lineage.outside or any(
            base.qualified_name == VALIDATED_MODEL
            or any(
                reference.definition == FIELD_TRANSFORM for reference in base.decorators
            )
            for base in lineage.classes[1:]
        )

    def is_dataclass(self, definition: ClassDefinition) -> bool:
        """
        :param definition: A class of the commit.
        :return: Whether its annotated attributes are the fields of its initializer.
        """
        return (
            definition.has_dataclass_decorator is StaticTruth.YES
            or self.is_validated_model(definition)
        )

    def fields(self, definition: ClassDefinition) -> tuple[Attribute, ...]:
        """
        :param definition: A dataclass of the commit.
        :return: Its fields in the order of its initializer, those it inherits first.
        """
        fields: dict[str, Attribute] = {}
        for owner in reversed(self.lineage(definition).classes):
            if not self.is_dataclass(owner):
                continue
            for attribute in self.own_fields(owner):
                fields[attribute.name] = attribute
        return tuple(fields.values())

    @staticmethod
    def own_fields(definition: ClassDefinition) -> Iterable[Attribute]:
        """
        :param definition: A class.
        :return: The attributes its body annotates, but for those of the class itself.
        """
        return (
            attribute
            for attribute in definition.attributes
            if attribute.place is AttributePlace.CLASS_BODY
            and attribute.declared_type.text is not None
            and "ClassVar" not in attribute.declared_type.text
        )
