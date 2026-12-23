"""
Questions about a commit's code, each an EQL query over the records of its catalogue.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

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
from basstler.code_catalogue.comparison import (
    CatalogueComparison,
    DefinitionChange,
    MissingMatch,
    UnmatchedReason,
)
from basstler.code_catalogue.definitions import (
    AnyDefinition,
    ClassDefinition,
    DefinitionKind,
    DefinitionPart,
    FunctionDefinition,
)
from basstler.code_catalogue.references import (
    AnyReference,
    Basis,
    DeclaredType,
    DefinitionPlace,
    UnknownReason,
    UnknownReference,
)
from basstler.code_questions.answer import (
    Answer,
    Finding,
    UndecidedFinding,
    UndecidedReason,
    WrittenAnswer,
)
from basstler.code_questions.exceptions import NameInSeveralFiles, NameNotInCatalogue

ROOT_CLASS = DefinitionPlace("builtins.object")
"""
The class every other inherits from, itself from none.
"""


class CodeQuestion(ABC):
    """
    A question about a commit's code.
    """

    @abstractmethod
    def answer(self) -> WrittenAnswer:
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

    file: PurePosixPath | None = None
    """
    The file defining it, needed only when several files of the commit define its name.
    """

    @abstractmethod
    def known_answer(self, asked: DefinitionPlace) -> Answer:
        """
        :param asked: The definition the question is about, which the commit defines or
            refers to.
        :return: The answer, without the files that cannot be read.
        """

    def answer(self) -> Answer:
        """
        :meth:`CodeQuestion.answer`, refusing a name that does not say which definition
        is meant.

        :raises NameNotInCatalogue: If the commit neither defines nor refers to it.
        :raises NameInSeveralFiles: If several files define it and none is named.
        """
        return replace(
            self.known_answer(self.asked), unreadable_files=self.unreadable_files
        )

    @property
    def unreadable_files(self) -> tuple[PurePosixPath, ...]:
        """
        The Python files of the commit that cannot be read.
        """
        return tuple(unreadable.file for unreadable in self.catalogue.unreadable_files)

    @property
    def asked(self) -> DefinitionPlace:
        """
        The definition the question is about.

        :raises NameNotInCatalogue: As :meth:`answer`.
        :raises NameInSeveralFiles: As :meth:`answer`.
        """
        places = {one.place for one in self.catalogue.definitions}
        files = sorted(
            place.file
            for place in places
            if place.qualified_name == self.qualified_name
            and self.file in (None, place.file)
        )
        if len(files) > 1:
            raise NameInSeveralFiles(self.qualified_name, tuple(files))
        asked = DefinitionPlace(self.qualified_name, files[0] if files else self.file)
        if files or any(
            reference.place == asked
            for one in self.catalogue.definitions
            for reference in one.references
        ):
            return asked
        last_name = self.qualified_name.rpartition(".")[2]
        raise NameNotInCatalogue(
            self.qualified_name,
            tuple(
                sorted(
                    {
                        place.qualified_name
                        for place in places
                        if place.qualified_name.endswith(f".{last_name}")
                    }
                )
            ),
            self.unreadable_files,
        )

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
class NamedBase:
    """
    One base a class names.
    """

    definition: ClassDefinition
    """
    The class.
    """

    reference: AnyReference
    """
    The base, as the class names it.
    """

    doubt: UnknownReason | UndecidedReason | None
    """
    Why the source does not say what the class inherits through the base, ``None`` when
    it does.
    """


@dataclass(frozen=True)
class SubclassQuestion(NameQuestion):
    """
    Which classes inherit from a class, at any depth.
    """

    def known_answer(self, asked: DefinitionPlace) -> Answer:
        bases = self.named_bases(asked)
        found = self.inheriting_from({asked}, bases)
        found_classes = {id(base.definition) for base in found}
        doubted = [
            base
            for base in bases
            if base.doubt is not None
            and id(base.definition) not in found_classes
            and base.definition.place != asked
        ]
        doubted_classes = {id(base.definition) for base in doubted}
        inheriting_doubt = [
            replace(base, doubt=UndecidedReason.UNDECIDED_BASE)
            for base in self.inheriting_from(
                {base.definition.place for base in doubted}, bases
            )
            if id(base.definition) not in found_classes | doubted_classes
            and base.definition.place != asked
        ]
        order = {id(one): position for position, one in enumerate(self.classes)}
        return Answer(
            tuple(Finding(base.definition, base.reference.text) for base in found),
            tuple(
                UndecidedFinding(base.definition, base.reference.text, base.doubt)
                for base in sorted(
                    (*doubted, *inheriting_doubt),
                    key=lambda base: order[id(base.definition)],
                )
            ),
        )

    @staticmethod
    def inheriting_from(
        places: set[DefinitionPlace], bases: list[NamedBase]
    ) -> list[NamedBase]:
        """
        :param places: Classes.
        :param bases: Every base the commit's classes name.
        :return: The first base that makes each class inherit from one of them, at any
            depth, in the catalogue's order.
        """
        found: dict[int, NamedBase] = {}
        reached = set(places)
        while places:
            base = variable(NamedBase, domain=bases)
            for one in an(
                entity(base).where(in_(base.reference.place, places))
            ).evaluate():
                found.setdefault(id(one.definition), one)
            places = {one.definition.place for one in found.values()} - reached
            reached |= places
        return [
            found.pop(id(base.definition))
            for base in bases
            if id(base.definition) in found
        ]

    @staticmethod
    def doubt_about(
        reference: AnyReference, asked: DefinitionPlace, values: set[DefinitionPlace]
    ) -> UnknownReason | UndecidedReason | None:
        """
        :param reference: A base a class names.
        :param asked: The class asked about.
        :param values: Every value the commit's modules assign.
        :return: As :attr:`NamedBase.doubt`.
        """
        if isinstance(reference, UnknownReference):
            return reference.reason
        if reference.place in values:
            return UndecidedReason.ALIAS
        is_outside_too = (
            asked.file is None
            and reference.file is None
            and reference.place not in (asked, ROOT_CLASS)
        )
        return UndecidedReason.BASE_OUTSIDE_COMMIT if is_outside_too else None

    def named_bases(self, asked: DefinitionPlace) -> list[NamedBase]:
        """
        :param asked: The class asked about.
        :return: Every base each of the commit's classes names, in order.
        """
        values = {
            one.place
            for one in self.catalogue.definitions
            if one.kind is DefinitionKind.MODULE_VALUE
        }
        return [
            NamedBase(one, reference, self.doubt_about(reference, asked, values))
            for one in self.classes
            for reference in one.bases
        ]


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

    def known_answer(self, asked: DefinitionPlace) -> Answer:
        parts = list(self.typed_parts)
        part = variable(TypedPart, domain=parts)
        reference = variable_from(part.declared_type.references)
        found = an(entity(part).where(reference.place == asked)).evaluate()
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
        unmatched = variable(
            DefinitionChange,
            domain=[
                one
                for one in self.comparison.changes
                if isinstance(one.match, MissingMatch)
            ],
        )
        return Answer(
            tuple(
                Finding(found.head)
                for found in an(
                    entity(change).where(
                        contains(change.changed_parts, DefinitionPart.BODY)
                    )
                ).evaluate()
            ),
            tuple(
                UndecidedFinding(found.latest, None, found.match.reason)
                for found in an(
                    entity(unmatched).where(
                        unmatched.match.reason != UnmatchedReason.NAME_IN_ONE_COMMIT
                    )
                ).evaluate()
            ),
            unreadable_files=tuple(
                sorted(
                    {
                        unreadable.file
                        for catalogue in (self.comparison.base, self.comparison.head)
                        for unreadable in catalogue.unreadable_files
                    }
                )
            ),
        )
