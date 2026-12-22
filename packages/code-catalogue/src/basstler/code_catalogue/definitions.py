"""
The records of a commit's definitions, which are also the shape they are written in as
JSON.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Hashable
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import Field

from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.references import (
    AnyReference,
    Basis,
    DeclaredType,
    DefinitionPlace,
)
from basstler.code_catalogue.syntax_hash import NormalisedCode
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


class DefinitionPart(StrEnum):
    """
    A part of a definition two commits may hold differently.
    """

    KIND = "kind"
    """
    What it defines.
    """

    FILE = "file"
    """
    The file holding it.
    """

    BODY = "body"
    """
    Its code, as :attr:`Definition.body_hash` covers it.
    """

    DOCUMENTATION = "documentation"
    """
    Its documentation, that of a class's attributes included.
    """

    SIGNATURE = "signature"
    """
    What a function takes and returns, as written.
    """

    DECORATORS = "decorators"
    """
    Its decorators, as written.
    """

    BASES = "bases"
    """
    A class's bases and the keywords after them, as written.
    """

    ATTRIBUTES = "attributes"
    """
    A class's attributes, with their annotations and values as written.
    """

    DECLARED_TYPE = "declared type"
    """
    What a value is annotated with, as written.
    """

    IMPORTS = "imports"
    """
    What a module's imports name.
    """

    CONDITION = "condition"
    """
    Whether it is in a block that may not run.
    """

    REFERENCED_DEFINITIONS = "referenced definitions"
    """
    What a name written the same refers to.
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
    In the body of one of its methods, on the instance or class the method is called on.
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
    What it is annotated with; a receiver without an annotation is not counted among
    the unknown types.
    """

    default: str | None
    """
    Its default as written, ``None`` when it has none.
    """

    lines: LineSpan
    """
    Its lines, its annotation and default included.
    """

    is_receiver: bool
    """
    Whether it is the first parameter of a method not known to be static, taking the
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
    Whether the decorator writes its initializer, which it does not when the class
    defines its own.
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

    lines: LineSpan
    """
    The lines of its first declaration, the string documenting it included.
    """

    declared_type: DeclaredType
    """
    What it is annotated with: by the class body, the last annotation there holding, or
    else by a method.
    """

    value: str | None
    """
    What the class body assigns to it, as written; ``None`` when it assigns nothing,
    assigns other names at once or assigns it more than once, or a method declares it.
    """

    docstring: str | None
    """
    The string right below its declaration.
    """

    docstring_lines: LineSpan | None
    """
    The lines of that string.
    """

    dataclass_field: DataclassFieldOptions | None
    """
    How the class's initializer takes it, both parts unknown when whether it is a field
    is; ``None`` when it is no field of a class known to have the standard dataclass
    decorator.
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
    What it is bound to, its text the dotted path the statement names: the package ``a``
    for ``import a.b``, whose text is ``a.b``; the module read by a wildcard import.
    """

    lines: LineSpan
    """
    The lines naming it, not those of the rest of its statement.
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

    is_conditional: bool
    """
    Whether it is in a block of its owner, such as an ``if`` or a ``try``, that may not
    run.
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

    docstring_lines: LineSpan | None
    """
    The lines of its documentation.
    """

    body_hash: str
    """
    A hash of its body that ignores formatting, comments and documentation; what a
    class, or a module, holds as definitions of their own is left out of its hash.
    """

    @property
    def place(self) -> DefinitionPlace:
        """
        Its name and file, which a reference to it holds too.
        """
        return DefinitionPlace(self.qualified_name, self.file)

    @property
    @abstractmethod
    def references(self) -> tuple[AnyReference, ...]:
        """
        Every reference it makes to another definition outside its body, in order.
        """

    @property
    def declared_types(self) -> tuple[DeclaredType, ...]:
        """
        What it annotates its values with, or that it does not, one for each parameter,
        result, attribute or value; none for the receiver of a method.
        """
        return ()

    @property
    def parts(self) -> dict[DefinitionPart, Hashable]:
        """
        What each of its parts but its file holds, equal when two definitions agree on
        that part.
        """
        return {
            DefinitionPart.KIND: self.kind,
            DefinitionPart.BODY: self.body_hash,
            DefinitionPart.CONDITION: self.is_conditional,
            DefinitionPart.DOCUMENTATION: self.docstring,
        }

    @property
    def referenced_definitions(self) -> dict[str, frozenset[str]]:
        """
        What each expression it refers to a definition by refers to: a qualified name,
        or why that is unknown.
        """
        referenced: dict[str, frozenset[str]] = {}
        for reference in self.references:
            referenced[reference.text] = referenced.get(reference.text, frozenset()) | {
                reference.definition
            }
        return referenced


class ModuleDefinition(Definition):
    """
    A Python file as the module it is imported as.
    """

    import_root: PurePosixPath | None
    """
    The directory of the commit its dotted path starts from, as a ``pyproject.toml``
    declares it, the deepest when it is imported from several; ``None`` when none does,
    which leaves how it is imported unknown.
    """

    name_basis: Basis
    """
    Whether a declared import root decides its dotted path; when unknown, the path only
    follows the enclosing directories that are packages.
    """

    imports: tuple[Import, ...]
    """
    What its imports bind, wherever in the file they are, ordered by name, text
    and line, each statement's apart.
    """

    kind: Literal[DefinitionKind.MODULE] = DefinitionKind.MODULE
    """
    That it is a module.
    """

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return tuple(name.reference for name in self.imports)

    @property
    def parts(self) -> dict[DefinitionPart, Hashable]:
        """
        :attr:`Definition.parts`, with the module's imports.
        """
        return super().parts | {
            DefinitionPart.IMPORTS: tuple(
                dict.fromkeys(
                    (name.bound_name, name.reference.text) for name in self.imports
                )
            )
        }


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
                for declared_type in self.declared_types
                for reference in declared_type.references
            ),
        )

    @property
    def declared_types(self) -> tuple[DeclaredType, ...]:
        """
        :attr:`Definition.declared_types`, the result's last.
        """
        return (
            *(
                parameter.declared_type
                for parameter in self.signature.parameters
                if not (parameter.is_receiver and parameter.declared_type.text is None)
            ),
            self.signature.returned_type,
        )

    @property
    def parts(self) -> dict[DefinitionPart, Hashable]:
        """
        :attr:`Definition.parts`, with the function's decorators and signature.
        """
        return super().parts | {
            DefinitionPart.DECORATORS: tuple(
                decorator.text for decorator in self.decorators
            ),
            DefinitionPart.SIGNATURE: (
                self.signature.is_asynchronous,
                self.signature.returned_type.text,
                tuple(
                    (
                        parameter.name,
                        parameter.kind,
                        parameter.declared_type.text,
                        parameter.default,
                    )
                    for parameter in self.signature.parameters
                ),
            ),
        }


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
    What it passes to the standard dataclass decorator, ``None`` unless
    :attr:`has_dataclass_decorator` is ``yes``.
    """

    attributes: tuple[Attribute, ...]
    """
    The attributes it declares itself: those its body assigns or annotates, in order,
    then those its methods assign on their receiver, but for a method that is static or
    binds the receiver's name again. What a loop, a ``with`` or an import of its body
    binds is left out, as is an augmented assignment in a method.
    """

    has_dataclass_decorator: StaticTruth = StaticTruth.UNKNOWN
    """
    Whether it is decorated with the standard dataclass decorator, unknown when what one
    of its decorators refers to is; without it, a base or another decorator may still
    make it a dataclass.
    """

    kind: Literal[DefinitionKind.CLASS] = DefinitionKind.CLASS
    """
    That it is a class.
    """

    @property
    def holds_only_definitions(self) -> bool:
        """
        Whether its body holds nothing but methods, classes and documentation.
        """
        return self.body_hash == NormalisedCode.from_nodes(()).hash

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return (
            *self.decorators,
            *self.bases,
            *(
                reference
                for declared_type in self.declared_types
                for reference in declared_type.references
            ),
        )

    @property
    def declared_types(self) -> tuple[DeclaredType, ...]:
        """
        :attr:`Definition.declared_types`, in the order of the attributes.
        """
        return tuple(attribute.declared_type for attribute in self.attributes)

    @property
    def parts(self) -> dict[DefinitionPart, Hashable]:
        """
        :attr:`Definition.parts`, with the class's decorators, bases and attributes, and
        the documentation of its attributes beside its own.
        """
        return super().parts | {
            DefinitionPart.DECORATORS: tuple(
                decorator.text for decorator in self.decorators
            ),
            DefinitionPart.BASES: (
                tuple(base.text for base in self.bases),
                self.keywords,
            ),
            DefinitionPart.ATTRIBUTES: tuple(
                (
                    attribute.name,
                    attribute.place,
                    attribute.declared_type.text,
                    attribute.value,
                )
                for attribute in self.attributes
            ),
            DefinitionPart.DOCUMENTATION: (
                self.docstring,
                tuple(
                    (attribute.name, attribute.docstring)
                    for attribute in self.attributes
                    if attribute.docstring is not None
                ),
            ),
        }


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

    value: str | None
    """
    What it is assigned, as written; ``None`` when it is only annotated, assigned with
    other names at once, or a type parameter.
    """

    @property
    def references(self) -> tuple[AnyReference, ...]:
        return self.declared_type.references

    @property
    def declared_types(self) -> tuple[DeclaredType, ...]:
        """
        :attr:`Definition.declared_types`, the value's own.
        """
        return (self.declared_type,)

    @property
    def parts(self) -> dict[DefinitionPart, Hashable]:
        """
        :attr:`Definition.parts`, with what the value is annotated with.
        """
        return super().parts | {
            DefinitionPart.DECLARED_TYPE: self.declared_type.text,
        }


AnyDefinition = (
    ModuleDefinition | ClassDefinition | FunctionDefinition | ValueDefinition
)
"""
A definition, told apart by its kind.
"""

DefinitionRecord = Annotated[AnyDefinition, Field(discriminator="kind")]
"""
A definition read back from JSON by the kind it names.
"""
