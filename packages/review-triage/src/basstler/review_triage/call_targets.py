"""
What a call reaches its callee through, and so the definitions it may reach.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from dataclasses import dataclass, field, replace
from enum import Enum, auto

from krrood.patterns.interface import Interface

from basstler.review_triage.call_scope import CallScope
from basstler.review_triage.definitions import ClassDefinition, Definition
from basstler.review_triage.receiver_inference import ReceiverInference
from basstler.review_triage.renames import DOTTED_NAME_SEPARATOR, RenameMap
from basstler.review_triage.signatures import Signature, SignatureReader

# %% definitions reached


@dataclass(frozen=True, kw_only=True)
class UnprovenDefinition:
    """
    What a call reaches when the source alone does not prove which definition it is.
    """


@dataclass(frozen=True, kw_only=True)
class ReachableDefinition:
    """
    One definition a call may reach, with the signature of calling it.
    """

    qualified_name: str
    """
    Its name, after the name of the class defining it for a method.
    """

    signature: Signature | None
    """
    The signature of calling it, ``None`` when it cannot be read.
    """

    definition: Definition | UnprovenDefinition = field(
        default_factory=UnprovenDefinition
    )
    """
    The function, method or class reached; the class for its generated initializer.
    """


# %% targets


class CallTarget(Interface):
    """
    What one call reaches its callee through, and so the definitions it may reach.
    """

    @abstractmethod
    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        """
        :param reader: Reads the base commit's signatures.
        :return: Each definition the call may reach.
        """

    @abstractmethod
    def in_base(self, *, renames: RenameMap) -> CallTarget:
        """
        :param renames: The renames the pull request makes throughout.
        :return: This target with every name the base commit spells differently.
        """

    @abstractmethod
    def looked_up_names(self) -> frozenset[str]:
        """
        :return: The names whose definitions this target looks up by name, to find
            them together with other calls' in one search.
        """

    def names_looked_up_in_base(self, *, renames: RenameMap) -> frozenset[str]:
        """
        :param renames: The renames the pull request makes throughout.
        :return: :meth:`looked_up_names` of this target under every reading of its names
            in the base commit.
        """
        return frozenset().union(
            *(
                self.in_base(renames=reading).looked_up_names()
                for reading in renames.original_name_readings
            )
        )

    @abstractmethod
    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :param reader: Reads the base commit's signatures.
        :return: Whether every definition of the callee's name may be reached, for want
            of knowing which class it belongs to.
        """


@dataclass(frozen=True, kw_only=True)
class UnprovenTarget(CallTarget):
    """
    A callee the source alone does not prove to be any definition, such as the result of
    another expression.
    """

    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        return []

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return self

    def looked_up_names(self) -> frozenset[str]:
        return frozenset()

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        return True


@dataclass(frozen=True, kw_only=True)
class NamedTarget(CallTarget):
    """
    A callee known by its name alone: every definition of the name may be reached.
    """

    callee: str
    """
    The last name of the called expression.
    """

    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        if self.callee.startswith("__"):
            return []
        definitions = reader.definitions.definitions_of(name=self.callee)
        return [
            ReachableDefinition(
                qualified_name=definition.qualified_name,
                signature=reader.signature_of(definition=definition),
                definition=definition,
            )
            for definition in definitions
        ]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(self, callee=renames.original_identifier(identifier=self.callee))

    def looked_up_names(self) -> frozenset[str]:
        return frozenset({self.callee})

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        return True


class ClassReach(Enum):
    """
    Which classes related to the receiver's class may define the method a call reaches.
    """

    HIERARCHY = auto()
    """
    The class, the classes it inherits from and those inheriting from it: the
    receiver is an instance of the class or of a subclass.
    """

    ANCESTORS = auto()
    """
    Only the classes it, or a subclass, inherits from: the receiver is ``super()``.
    """


@dataclass(frozen=True, kw_only=True)
class MethodTarget(CallTarget):
    """
    A method of an object of a known class, or of a subclass of it.
    """

    callee: str
    """
    The method's name.
    """

    class_name: str
    """
    The name of the receiver's class.
    """

    reach: ClassReach = ClassReach.HIERARCHY
    """
    Which related classes may define the method reached.
    """

    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        index = reader.definitions
        if not index.reads_hierarchy_of(name=self.class_name):
            return [
                ReachableDefinition(
                    qualified_name=self.qualified_method_name(
                        class_name=self.class_name
                    ),
                    signature=None,
                )
            ]
        lower = [
            *index.classes_named(name=self.class_name),
            *index.subclasses_of(name=self.class_name),
        ]
        upper = index.ancestors_of(classes=lower)
        classes = [*lower, *upper]
        if self.reach is ClassReach.ANCESTORS:
            classes = [definition for definition in upper if definition not in lower]
        return [
            ReachableDefinition(
                qualified_name=self.qualified_method_name(class_name=definition.name),
                signature=reader.method_signature(
                    definition=definition, name=self.callee
                ),
                definition=definition.method(name=self.callee) or definition,
            )
            for definition in classes
            if reader.defines(definition=definition, name=self.callee)
        ]

    def qualified_method_name(self, *, class_name: str) -> str:
        """
        :param class_name: The name of a class the method may be defined in.
        :return: The method's name after the class's.
        """
        return f"{class_name}{DOTTED_NAME_SEPARATOR}{self.callee}"

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            class_name=renames.original_identifier(identifier=self.class_name),
        )

    def looked_up_names(self) -> frozenset[str]:
        return frozenset()

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        return False


@dataclass(frozen=True, kw_only=True)
class ClassTarget(CallTarget):
    """
    A class of a known name, or a subclass of it, called to make an instance.
    """

    class_name: str
    """
    The class's name.
    """

    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        index = reader.definitions
        if not index.reads_hierarchy_of(name=self.class_name):
            return [ReachableDefinition(qualified_name=self.class_name, signature=None)]
        classes: list[ClassDefinition] = [
            *index.classes_named(name=self.class_name),
            *index.subclasses_of(name=self.class_name),
        ]
        return [
            ReachableDefinition(
                qualified_name=definition.qualified_name,
                signature=reader.signature_of(definition=definition),
                definition=definition,
            )
            for definition in classes
        ]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self, class_name=renames.original_identifier(identifier=self.class_name)
        )

    def looked_up_names(self) -> frozenset[str]:
        return frozenset()

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        return False


@dataclass(frozen=True, kw_only=True)
class AttributeMethodTarget(CallTarget):
    """
    A method of an attribute of ``self``: of the class the enclosing class declares it
    to hold, or found by name when no class is declared.
    """

    callee: str
    """
    The method's name.
    """

    owner_class: str
    """
    The name of the class whose instance holds the attribute.
    """

    attribute: str
    """
    The attribute's name.
    """

    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        declared = reader.attribute_class(
            class_name=self.owner_class, attribute=self.attribute
        )
        if declared is None:
            return NamedTarget(callee=self.callee).reachable_definitions(reader=reader)
        return MethodTarget(
            callee=self.callee, class_name=declared
        ).reachable_definitions(reader=reader)

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            owner_class=renames.original_identifier(identifier=self.owner_class),
            attribute=renames.original_identifier(identifier=self.attribute),
        )

    def looked_up_names(self) -> frozenset[str]:
        return frozenset()

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        return (
            reader.attribute_class(
                class_name=self.owner_class, attribute=self.attribute
            )
            is None
        )


@dataclass(frozen=True, kw_only=True)
class InferredMethodTarget(CallTarget):
    """
    A method of a receiver whose class an inference finds, found by name when it finds
    none or the base commit defines no class of that name.
    """

    callee: str
    """
    The method's name.
    """

    receiver: ast.expr
    """
    The expression the method is called on, in the base version.
    """

    scope: CallScope
    """
    What the code around the call tells about the names it uses.
    """

    inference: ReceiverInference
    """
    Finds the receiver's class.
    """

    renames: RenameMap = RenameMap()
    """
    The renames from the names the receiver is spelled with to the base commit's.
    """

    def receiver_class(self, *, reader: SignatureReader) -> str | None:
        """
        :param reader: Reads the base commit's signatures.
        :return: The base commit's name of the receiver's class, ``None`` when it is
            not found or the base commit defines no class of that name.
        """
        found = self.inference.receiver_class(
            receiver=self.receiver,
            scope=self.scope,
            reader=reader,
            renames=self.renames,
        )
        if found is None or not reader.definitions.classes_named(name=found):
            return None
        return found

    def reachable_definitions(
        self, *, reader: SignatureReader
    ) -> list[ReachableDefinition]:
        owner = self.receiver_class(reader=reader)
        if owner is None:
            return NamedTarget(callee=self.callee).reachable_definitions(reader=reader)
        return MethodTarget(callee=self.callee, class_name=owner).reachable_definitions(
            reader=reader
        )

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            renames=renames,
        )

    def looked_up_names(self) -> frozenset[str]:
        return frozenset({self.callee})

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        return self.receiver_class(reader=reader) is None


# %% what a call reaches in the base commit


@dataclass(frozen=True, kw_only=True)
class BaseCommitReach:
    """
    The definitions of the base commit a call may reach, whichever of the names it uses
    the pull request renamed.
    """

    definitions: tuple[ReachableDefinition, ...]
    """
    The definitions.
    """

    known_by_name_only: bool
    """
    :meth:`CallTarget.known_by_name_only` of what the call reaches them through.
    """

    @classmethod
    def from_target(
        cls, *, target: CallTarget, reader: SignatureReader, renames: RenameMap
    ) -> BaseCommitReach:
        """
        :param target: What a call reaches its callee through, in the head commit's
            names.
        :param reader: Reads the base commit's signatures.
        :param renames: The renames the pull request makes throughout.
        :return: What it may reach: the definitions of a known class under any reading
            of the names, or those of the callee's name when no reading knows one.
        """
        targets = [
            target.in_base(renames=reading)
            for reading in renames.original_name_readings
        ]
        of_known_class = [
            each for each in targets if not each.known_by_name_only(reader=reader)
        ]
        return cls(
            definitions=tuple(
                definition
                for each in of_known_class or targets
                for definition in each.reachable_definitions(reader=reader)
            ),
            known_by_name_only=not of_known_class,
        )
