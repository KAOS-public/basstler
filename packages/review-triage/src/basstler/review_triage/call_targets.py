"""
What a call reaches its callee through, and so the definitions it may reach.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from enum import Enum, auto

from basstler.review_triage.call_scope import CallScope
from basstler.review_triage.definitions import ClassDefinition
from basstler.review_triage.receiver_inference import ReceiverInference
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.signatures import Signature, SignatureReader

# %% targets


class CallTarget(ABC):
    """
    What one call reaches its callee through, and so the definitions it may reach.
    """

    @abstractmethod
    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        """
        :param reader: Reads the base commit's signatures.
        :return: The signature of each definition the call may reach, ``None`` for
            one that cannot be read.
        """

    @abstractmethod
    def in_base(self, *, renames: RenameMap) -> CallTarget:
        """
        :param renames: The renames the pull request makes throughout.
        :return: This target with every name the base commit spells differently.
        """

    def looked_up_names(self) -> frozenset[str]:
        """
        :return: The names whose definitions this target looks up by name, to find
            them together with other calls' in one search.
        """
        return frozenset()

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :param reader: Reads the base commit's signatures.
        :return: Whether every definition of the callee's name may be reached, for want
            of knowing which class it belongs to.
        """
        return False


@dataclass(frozen=True, kw_only=True)
class NamedTarget(CallTarget):
    """
    A callee known by its name alone: every definition of the name may be reached.
    """

    callee: str
    """
    The last name of the called expression.
    """

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        if self.callee.startswith("__"):
            return []
        definitions = reader.definitions.definitions_of(name=self.callee)
        return [
            reader.signature_of(definition=definition) for definition in definitions
        ]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(self, callee=renames.original_identifier(identifier=self.callee))

    def looked_up_names(self) -> frozenset[str]:
        """
        :meth:`CallTarget.looked_up_names`: the callee's name.
        """
        return frozenset({self.callee})

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :meth:`CallTarget.known_by_name_only`: always.
        """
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

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        index = reader.definitions
        if not index.reads_hierarchy_of(name=self.class_name):
            return [None]
        lower = [
            *index.classes_named(name=self.class_name),
            *index.subclasses_of(name=self.class_name),
        ]
        upper = index.ancestors_of(classes=lower)
        classes = [*lower, *upper]
        if self.reach is ClassReach.ANCESTORS:
            classes = [definition for definition in upper if definition not in lower]
        return [
            reader.method_signature(definition=definition, name=self.callee)
            for definition in classes
            if reader.defines(definition=definition, name=self.callee)
        ]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            class_name=renames.original_identifier(identifier=self.class_name),
        )


@dataclass(frozen=True, kw_only=True)
class ClassTarget(CallTarget):
    """
    A class of a known name, or a subclass of it, called to make an instance.
    """

    class_name: str
    """
    The class's name.
    """

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        index = reader.definitions
        if not index.reads_hierarchy_of(name=self.class_name):
            return [None]
        classes: list[ClassDefinition] = [
            *index.classes_named(name=self.class_name),
            *index.subclasses_of(name=self.class_name),
        ]
        return [reader.signature_of(definition=definition) for definition in classes]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self, class_name=renames.original_identifier(identifier=self.class_name)
        )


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

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        declared = reader.attribute_class(
            class_name=self.owner_class, attribute=self.attribute
        )
        if declared is None:
            return NamedTarget(callee=self.callee).reachable_signatures(reader=reader)
        return MethodTarget(
            callee=self.callee, class_name=declared
        ).reachable_signatures(reader=reader)

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            owner_class=renames.original_identifier(identifier=self.owner_class),
            attribute=renames.original_identifier(identifier=self.attribute),
        )

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :meth:`CallTarget.known_by_name_only`: when no class is declared for the
        attribute.
        """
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

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        owner = self.receiver_class(reader=reader)
        if owner is None:
            return NamedTarget(callee=self.callee).reachable_signatures(reader=reader)
        return MethodTarget(callee=self.callee, class_name=owner).reachable_signatures(
            reader=reader
        )

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            renames=renames,
        )

    def looked_up_names(self) -> frozenset[str]:
        """
        :meth:`CallTarget.looked_up_names`: the method's name, for finding it by name.
        """
        return frozenset({self.callee})

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :meth:`CallTarget.known_by_name_only`: when the receiver's class is not found.
        """
        return self.receiver_class(reader=reader) is None
