"""
The records of a commit's definitions, which are also the shape they are written in as
JSON.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal

from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.references import (
    AnyReference,
    Basis,
    DeclaredType,
)
from basstler.json_model import ValidatedJSONModel

# %% the vocabulary


class DefinitionKind(StrEnum):
    """
    What a definition defines.
    """

    MODULE = "module"
    """
    A Python file.
    """

    CLASS = "class"
    """
    A class, wherever it is defined.
    """

    FUNCTION = "function"
    """
    A function no class body holds directly.
    """

    METHOD = "method"
    """
    A function a class body holds, a property included.
    """

    MODULE_VALUE = "module value"
    """
    A name the module assigns at its top level, such as a constant or a type alias.
    """

    TYPE_PARAMETER = "type parameter"
    """
    A type parameter a class, function or alias declares in square brackets.
    """


class ParameterKind(StrEnum):
    """
    How an argument reaches a parameter.
    """

    POSITIONAL_ONLY = "positional only"
    """
    By position alone.
    """

    POSITIONAL_OR_KEYWORD = "positional or keyword"
    """
    By position or by name.
    """

    REMAINING_POSITIONAL = "remaining positional"
    """
    As the tuple a ``*`` parameter collects.
    """

    KEYWORD_ONLY = "keyword only"
    """
    By name alone.
    """

    REMAINING_KEYWORD = "remaining keyword"
    """
    As the mapping a ``**`` parameter collects.
    """


class StaticTruth(StrEnum):
    """
    Whether something holds, as far as the source alone decides it.
    """

    YES = "yes"
    """
    It holds.
    """

    NO = "no"
    """
    It does not hold.
    """

    UNKNOWN = "unknown"
    """
    The source computes it, so nothing is claimed.
    """


class AttributePlace(StrEnum):
    """
    Where a class declares an attribute.
    """

    CLASS_BODY = "class body"
    """
    In the class's own body.
    """

    METHOD_BODY = "method body"
    """
    On the instance, in the body of one of its methods.
    """


# %% parts of a definition


class Parameter(ValidatedJSONModel):
    """
    One parameter of a function.
    """

    name: str
    """
    The parameter's name.
    """

    kind: ParameterKind
    """
    How an argument reaches it.
    """

    declared_type: DeclaredType
    """
    What it is annotated with.
    """

    default: str | None
    """
    Its default as written, ``None`` when it has none.
    """

    is_receiver: bool
    """
    Whether it is the first parameter of a method that is not static, taking the
    instance or class the method is called on.
    """


class Signature(ValidatedJSONModel):
    """
    What a function takes and returns.
    """

    parameters: tuple[Parameter, ...]
    """
    Its parameters, in order.
    """

    returned_type: DeclaredType
    """
    What its result is annotated with.
    """

    is_asynchronous: bool
    """
    Whether it is defined with ``async def``.
    """


class DataclassOptions(ValidatedJSONModel):
    """
    What a class passes to the standard dataclass decorator.
    """

    is_frozen: StaticTruth
    """
    Whether its instances refuse assignment.
    """

    is_keyword_only: StaticTruth
    """
    Whether its fields are passed by name alone unless they say otherwise.
    """

    generates_initializer: StaticTruth
    """
    Whether the decorator writes its initializer.
    """


class DataclassFieldOptions(ValidatedJSONModel):
    """
    How a dataclass's generated initializer takes one field.
    """

    is_initialized: StaticTruth
    """
    Whether the initializer takes it.
    """

    is_keyword_only: StaticTruth
    """
    Whether it is passed by name alone.
    """


class Attribute(ValidatedJSONModel):
    """
    One attribute a class declares itself, other than its methods.
    """

    name: str
    """
    The attribute's name.
    """

    place: AttributePlace
    """
    Where the class declares it.
    """

    line: int
    """
    The line of its first declaration.
    """

    declared_type: DeclaredType
    """
    What it is annotated with.
    """

    value: str | None
    """
    What the class body assigns to it, as written; ``None`` when it assigns nothing or
    a method declares it.
    """

    docstring: str | None
    """
    The string right below its declaration.
    """

    dataclass_field: DataclassFieldOptions | None
    """
    How the class's initializer takes it, ``None`` when it is no field of a class with
    the standard dataclass decorator.
    """


class Import(ValidatedJSONModel):
    """
    One name an import statement binds.
    """

    bound_name: str
    """
    The name the rest of the file uses; ``*`` for a wildcard import.
    """

    reference: AnyReference
    """
    What it is bound to, its text the dotted path the statement names; the module read
    by a wildcard import.
    """


# %% the definitions


class Definition(ValidatedJSONModel, ABC):
    """
    One definition of a commit.
    """

    name: str
    """
    The name it is defined by; a module's last component.
    """

    qualified_name: str
    """
    The dotted path of its module, then its path within the module as Python spells
    ``__qualname__``, ``<locals>`` after a function included.
    """

    module: str
    """
    The dotted path of the module holding it.
    """

    owner: str | None
    """
    The qualified name of the definition directly holding it, ``None`` for a module.
    """

    occurrence: int
    """
    One for the first definition of its qualified name in the file, two for the second,
    as a property's setter or an overload is.
    """

    file: PurePosixPath
    """
    The file holding it, from the commit's root.
    """

    lines: LineSpan
    """
    Its lines, its decorators and the string documenting a value included.
    """

    docstring: str | None
    """
    Its documentation, without its indentation, ``None`` when it has none.
    """

    body_hash: str
    """
    A hash of its body that ignores formatting, comments and documentation; what a
    class, or a module, holds as definitions of their own is left out of its hash.
    """

    @property
    @abstractmethod
    def references(self) -> tuple[AnyReference, ...]:
        """
        Every reference it makes to another definition outside its body, in order.
        """


class ModuleDefinition(Definition):
    """
    A Python file as the module it is imported as.
    """

    import_root: PurePosixPath | None
    """
    The directory of the commit its dotted path starts from, as a ``pyproject.toml``
    declares it; ``None`` when none does, which leaves how it is imported unknown.
    """

    name_basis: Basis
    """
    Whether a declared import root decides its dotted path; when unknown, the path only
    follows the enclosing directories that are packages.
    """

    imports: tuple[Import, ...]
    """
    What its imports bind, wherever in the file they are, ordered by name and text.
    """

    kind: Literal[DefinitionKind.MODULE] = DefinitionKind.MODULE
    """
    That it is a module.
    """

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return tuple(name.reference for name in self.imports)


class FunctionDefinition(Definition):
    """
    A function or method.
    """

    kind: Literal[DefinitionKind.FUNCTION, DefinitionKind.METHOD]
    """
    Whether a class body holds it directly.
    """

    decorators: tuple[AnyReference, ...]
    """
    Its decorators, the outermost first, each referring to what is applied or called.
    """

    signature: Signature
    """
    What it takes and returns.
    """

    returns_its_argument: bool
    """
    Whether it is an undecorated function of one parameter that only returns it.
    """

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return (
            *self.decorators,
            *(
                reference
                for parameter in self.signature.parameters
                for reference in parameter.declared_type.references
            ),
            *self.signature.returned_type.references,
        )


class ClassDefinition(Definition):
    """
    A class.
    """

    decorators: tuple[AnyReference, ...]
    """
    Its decorators, the outermost first, each referring to what is applied or called.
    """

    bases: tuple[AnyReference, ...]
    """
    Its base classes, in order, each referring to the class without its type arguments.
    """

    keywords: tuple[str, ...]
    """
    The keywords its header passes, such as a metaclass, as written.
    """

    dataclass_options: DataclassOptions | None
    """
    What it passes to the standard dataclass decorator, ``None`` without that
    decorator, though a base or another decorator may still make it one.
    """

    attributes: tuple[Attribute, ...]
    """
    The attributes it declares itself, in the order they are first declared.
    """

    kind: Literal[DefinitionKind.CLASS] = DefinitionKind.CLASS
    """
    That it is a class.
    """

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return (
            *self.decorators,
            *self.bases,
            *(
                reference
                for attribute in self.attributes
                for reference in attribute.declared_type.references
            ),
        )


class ValueDefinition(Definition):
    """
    A name bound to a value: a module's constant or alias, or a type parameter.
    """

    kind: Literal[DefinitionKind.MODULE_VALUE, DefinitionKind.TYPE_PARAMETER]
    """
    Whether the module assigns it or a definition declares it as a type parameter.
    """

    declared_type: DeclaredType
    """
    What it is annotated with; the bound of a type parameter.
    """

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return self.declared_type.references


AnyDefinition = (
    ModuleDefinition | ClassDefinition | FunctionDefinition | ValueDefinition
)
"""
A definition, told apart by its kind.
"""
