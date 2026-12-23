"""
The names a definition's source refers to other definitions by, each saying whether what
it refers to was derived from the source or stays unknown.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal

from basstler.json_model import ValidatedJSONModel

# %% how a fact is known


class Basis(StrEnum):
    """
    How a fact of the catalogue is known.
    """

    DERIVED = "derived"
    """
    Read from the source alone.
    """

    UNKNOWN = "unknown"
    """
    The source alone does not decide it, so nothing is claimed.
    """


class UnknownReason(StrEnum):
    """
    Why reading the source alone leaves a fact unknown.
    """

    NOT_ANNOTATED = "not annotated"
    """
    The source declares no type.
    """

    NOT_A_NAME = "not a name"
    """
    The expression is no plain dotted name, as one computed by a call is not.
    """

    UNPARSABLE_TEXT = "unparsable text"
    """
    The annotation is a string that is not a Python expression.
    """

    TEXT_OF_UNKNOWN_USE = "text of unknown use"
    """
    The annotation is a string within the square brackets of something that may not read
    it as a type, being neither the standard library's nor the commit's.
    """

    NAME_NOT_BOUND = "name not bound"
    """
    Nothing in the file binds the name before it is read, nor is it a builtin.
    """

    SEVERAL_BINDINGS = "several bindings"
    """
    The name is bound in several ways, and which one holds is decided when it runs.
    """

    WILDCARD_IMPORT = "wildcard import"
    """
    The name may come from an ``import *``.
    """

    VALUE_WITHOUT_RECORD = "value without record"
    """
    The name is bound to a value the catalogue holds no definition of, such as a
    parameter or a loop variable.
    """

    ATTRIBUTE_OF_VALUE = "attribute of value"
    """
    The name reads an attribute of a value or function, whose class is not followed.
    """

    MEMBER_NOT_FOUND = "member not found"
    """
    The module or class it is read from does not define it itself.
    """

    MODULE_NOT_FOUND = "module not found"
    """
    The commit holds part of the package it is imported from, but not that module.
    """

    SEVERAL_MODULES = "several modules"
    """
    Several files of the commit are imported by that module's name.
    """

    UNDECLARED_IMPORT_ROOT = "undeclared import root"
    """
    A file of the commit may be that module, but no project file declares the import root
    it would be imported from.
    """

    UNREADABLE_MODULE = "unreadable module"
    """
    The module it is imported from cannot be read.
    """

    STANDARD_MODULE_TOO = "standard module too"
    """
    The commit and the standard library each have a module of that name, and the import
    path decides which is imported.
    """

    PRIVATE_NAME = "private name"
    """
    The name starts with two underscores, and Python puts the name of the class before
    it where a class body reads or binds it.
    """


# %% references


@dataclass(frozen=True)
class DefinitionPlace:
    """
    The name and file of a definition: two files may define one name.
    """

    qualified_name: str
    """
    Its qualified name, or the path it is imported by when the commit does not hold it.
    """

    file: PurePosixPath | None = None
    """
    The file of the commit defining it, ``None`` when the commit does not hold it.
    """

    def __hash__(self) -> int:
        """
        :return: The hash of the name alone, which few definitions share.
        """
        return hash(self.qualified_name)


class Reference(ValidatedJSONModel, ABC):
    """
    An expression of the source that refers to a definition by name.
    """

    text: str
    """
    The whole expression as written, spelled by :func:`ast.unparse`.
    """

    name: str | None
    """
    The last name of the reference as written, ``None`` when it is no name.
    """

    @property
    @abstractmethod
    def definition(self) -> str:
        """
        The qualified name of what it refers to, or why that is unknown.
        """

    @property
    @abstractmethod
    def place(self) -> DefinitionPlace | None:
        """
        What it refers to, ``None`` when that is unknown.
        """


class DerivedReference(Reference):
    """
    A reference whose definition the source decides.
    """

    qualified_name: str
    """
    The qualified name of what it refers to; the path it is imported by when the commit
    does not hold its definition.
    """

    file: PurePosixPath | None = None
    """
    The file of the commit defining it, ``None`` when the commit does not hold it.
    """

    basis: Literal[Basis.DERIVED] = Basis.DERIVED
    """
    That the source decides it.
    """

    @property
    def definition(self) -> str:
        return self.qualified_name

    @property
    def place(self) -> DefinitionPlace:
        return DefinitionPlace(self.qualified_name, self.file)


class UnknownReference(Reference):
    """
    A reference whose definition the source alone does not decide.
    """

    reason: UnknownReason
    """
    Why it is unknown.
    """

    basis: Literal[Basis.UNKNOWN] = Basis.UNKNOWN
    """
    That nothing is claimed of what it refers to.
    """

    @property
    def definition(self) -> str:
        return self.reason

    @property
    def place(self) -> None:
        return None


AnyReference = DerivedReference | UnknownReference
"""
A reference, told apart by its basis.
"""


# %% declared types


class Annotation(ValidatedJSONModel):
    """
    The type a value is annotated with.
    """

    text: str
    """
    The annotation as written, spelled by :func:`ast.unparse`.
    """

    references: tuple[AnyReference, ...]
    """
    Every name it refers to a type by, in the order written, the types inside a
    container or a union included; what ``Literal`` and ``Annotated`` list is left out.
    """

    basis: Literal[Basis.DERIVED] = Basis.DERIVED
    """
    That the source states it; each of :attr:`references` has a basis of its own.
    """


class MissingAnnotation(ValidatedJSONModel):
    """
    The type of a value the source does not annotate.
    """

    reason: Literal[UnknownReason.NOT_ANNOTATED] = UnknownReason.NOT_ANNOTATED
    """
    Why the type is unknown.
    """

    basis: Literal[Basis.UNKNOWN] = Basis.UNKNOWN
    """
    That nothing is claimed of the value's type.
    """

    @property
    def text(self) -> None:
        """
        No text, as :attr:`Annotation.text` of an annotation that is not written.
        """
        return None

    @property
    def references(self) -> tuple[AnyReference, ...]:
        """
        No reference, as :attr:`Annotation.references` of an annotation naming no type.
        """
        return ()


DeclaredType = Annotation | MissingAnnotation
"""
What the source declares a value's type to be, told apart by its basis.
"""
