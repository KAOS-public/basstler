"""
Questions about a commit's code, each an EQL query over the records of its catalogue.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from krrood.entity_query_language.factories import (
    an,
    contains,
    entity,
    in_,
    set_of,
    variable,
    variable_from,
)

from basstler.code_catalogue.catalogue import CommitCatalogue
from basstler.code_catalogue.comparison import CatalogueComparison, DefinitionChange
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    ClassDefinition,
    DefinitionPart,
    FunctionDefinition,
)
from basstler.code_catalogue.references import (
    AnyReference,
    Basis,
    DeclaredType,
)
from basstler.code_questions.answer import Answer, Finding, UndecidedFinding
from basstler.code_questions.exceptions import NameNotInCatalogue


class CodeQuestion(ABC):
    """
    A question about a commit's code.
    """

    @abstractmethod
    def answer(self) -> Answer:
        """
        :return: What the source shows, with what it leaves open.
        """


# %% questions about one name


@dataclass(frozen=True)
class NameQuestion(CodeQuestion, ABC):
    """
    A question about what refers to one definition.
    """

    catalogue: CommitCatalogue
    """
    The commit's definitions.
    """

    qualified_name: str
    """
    The definition's qualified name, or the path it is imported by when the commit does
    not define it.
    """

    @abstractmethod
    def known_answer(self) -> Answer:
        """
        :return: The answer, the name being one the commit defines or refers to.
        """

    def answer(self) -> Answer:
        """
        :meth:`CodeQuestion.answer`, refusing a name that is not in the catalogue.

        :raises NameNotInCatalogue: If the commit neither defines nor refers to it.
        """
        names = {one.qualified_name for one in self.catalogue.definitions}
        if self.qualified_name not in names and not any(
            reference.definition == self.qualified_name
            for one in self.catalogue.definitions
            for reference in one.references
        ):
            last_name = self.qualified_name.rpartition(".")[2]
            raise NameNotInCatalogue(
                self.qualified_name,
                tuple(sorted(name for name in names if name.endswith(f".{last_name}"))),
            )
        return self.known_answer()

    @property
    def classes(self) -> list[ClassDefinition]:
        """
        The commit's classes.
        """
        return [
            one
            for one in self.catalogue.definitions
            if isinstance(one, ClassDefinition)
        ]


# %% inheritance


@dataclass(frozen=True)
class SubclassQuestion(NameQuestion):
    """
    Which classes inherit from a class, at any depth.
    """

    def known_answer(self) -> Answer:
        found = self.inheriting_from({self.qualified_name})
        found_names = {one.qualified_name for one, _ in found}
        inheriting_class = variable(ClassDefinition, domain=self.classes)
        base = variable_from(inheriting_class.bases)
        unknown = [
            (result[inheriting_class], result[base])
            for result in an(
                set_of(inheriting_class, base).where(base.basis == Basis.UNKNOWN)
            ).evaluate()
        ]
        return Answer(
            tuple(Finding(one, reference.text) for one, reference in found),
            tuple(
                UndecidedFinding(one, reference.text, reference.reason)
                for one, reference in unknown
                if one.qualified_name not in found_names
            ),
        )

    def inheriting_from(
        self, names: set[str]
    ) -> list[tuple[ClassDefinition, AnyReference]]:
        """
        :param names: The qualified names of classes.
        :return: Every class inheriting from one of them, at any depth, in the
            catalogue's order, with the first base that makes it one.
        """
        found: dict[int, tuple[ClassDefinition, AnyReference]] = {}
        reached = set(names)
        while names:
            inheriting_class = variable(ClassDefinition, domain=self.classes)
            base = variable_from(inheriting_class.bases)
            for result in an(
                set_of(inheriting_class, base).where(in_(base.definition, names))
            ).evaluate():
                one = result[inheriting_class]
                found.setdefault(id(one), (one, result[base]))
            names = {one.qualified_name for one, _ in found.values()} - reached
            reached |= names
        return [found[id(one)] for one in self.classes if id(one) in found]


# %% types


@dataclass(frozen=True)
class TypedPart:
    """
    A part of a definition that declares a type.
    """

    definition: AnyDefinition
    """
    The definition.
    """

    label: str
    """
    What the part is, up to its annotation: a name and a colon, or that it returns.
    """

    declared_type: DeclaredType
    """
    What it is annotated with.
    """

    @property
    def text(self) -> str:
        """
        The part as written.
        """
        return f"{self.label} {self.declared_type.text}"


@dataclass(frozen=True)
class TypeQuestion(NameQuestion, ABC):
    """
    Which definitions declare a part of theirs to hold a type, alone or in a container
    or union.
    """

    @property
    @abstractmethod
    def typed_parts(self) -> Iterator[TypedPart]:
        """
        Every part of the commit's definitions the question covers.
        """

    def known_answer(self) -> Answer:
        parts = list(self.typed_parts)
        part = variable(TypedPart, domain=parts)
        reference = variable_from(part.declared_type.references)
        found = an(
            entity(part).where(reference.definition == self.qualified_name)
        ).evaluate()
        unknown_part = variable(TypedPart, domain=parts)
        unknown_reference = variable_from(unknown_part.declared_type.references)
        unknown = an(
            set_of(unknown_part, unknown_reference).where(
                unknown_reference.basis == Basis.UNKNOWN
            )
        ).evaluate()
        unannotated_part = variable(TypedPart, domain=parts)
        unannotated = an(
            entity(unannotated_part).where(
                unannotated_part.declared_type.basis == Basis.UNKNOWN
            )
        ).evaluate()
        return Answer(
            tuple(
                Finding(one.definition, one.text)
                for one in self.without_repetition(found)
            ),
            tuple(
                UndecidedFinding(
                    result[unknown_part].definition,
                    result[unknown_part].text,
                    result[unknown_reference].reason,
                )
                for result in unknown
            ),
            len(list(unannotated)),
        )

    @staticmethod
    def without_repetition(parts: Iterable[TypedPart]) -> list[TypedPart]:
        """
        :param parts: Parts, one annotation naming the type twice listed twice.
        :return: Each part once.
        """
        return list({id(part): part for part in parts}.values())


@dataclass(frozen=True)
class FieldTypeQuestion(TypeQuestion):
    """
    Which classes declare an attribute holding a type.
    """

    @property
    def typed_parts(self) -> Iterator[TypedPart]:
        for one in self.classes:
            for attribute in one.attributes:
                yield TypedPart(one, f"{attribute.name}:", attribute.declared_type)


@dataclass(frozen=True)
class SignatureTypeQuestion(TypeQuestion):
    """
    Which functions take or return a type.
    """

    @property
    def typed_parts(self) -> Iterator[TypedPart]:
        for one in self.catalogue.definitions:
            if not isinstance(one, FunctionDefinition):
                continue
            for parameter in one.signature.parameters:
                if not parameter.is_receiver:
                    yield TypedPart(one, f"{parameter.name}:", parameter.declared_type)
            yield TypedPart(one, "returns", one.signature.returned_type)


# %% changes


@dataclass(frozen=True)
class BodyChangeQuestion(CodeQuestion):
    """
    Which definitions two commits both have, with another body.
    """

    comparison: CatalogueComparison
    """
    The two commits.
    """

    def answer(self) -> Answer:
        change = variable(DefinitionChange, domain=list(self.comparison.changes))
        return Answer(
            tuple(
                Finding(found.head)
                for found in an(
                    entity(change).where(
                        contains(change.changed_parts, DefinitionPart.BODY)
                    )
                ).evaluate()
            )
        )
