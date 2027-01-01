"""
The parameters a call may pass positionally to a function, method or class, read from
its definition and the definitions it inherits from.
"""

from __future__ import annotations

import builtins
from dataclasses import dataclass
from enum import StrEnum

from basstler.review_triage.definitions import (
    ClassDefinition,
    DataclassName,
    DataclassField,
    Definition,
    DefinitionIndex,
    FunctionDefinition,
)
from basstler.review_triage.python_source import AnnotatedType

# %% names the reading recognises


class SpecialMethodName(StrEnum):
    """
    The names of the methods Python calls on its own.
    """

    INITIALIZER = "__init__"
    """
    The method a call of a class passes its arguments to.
    """


class ArgumentlessBase(StrEnum):
    """
    Base classes that add neither fields nor initializer parameters.
    """

    OBJECT = "object"
    """
    The base of every class.
    """

    ABSTRACT_BASE_CLASS = "ABC"
    """
    The helper base making a class abstract.
    """

    GENERIC = "Generic"
    """
    The base declaring a class's type parameters.
    """

    PROTOCOL = "Protocol"
    """
    The base making a class a structural interface.
    """


class SignaturePreservingDecorator(StrEnum):
    """
    The decorators known to leave the parameters of what they decorate as written.
    """

    ABSTRACT_METHOD = "abstractmethod"
    """
    Marks a method abstract.
    """

    CACHE = "cache"
    """
    Keeps every result of a function.
    """

    CLASS_METHOD = "classmethod"
    """
    Passes a method its class as first argument.
    """

    DATACLASS = DataclassName.DECORATOR
    """
    Generates a class's initializer from its fields.
    """

    FINAL = "final"
    """
    Forbids overriding or subclassing.
    """

    LEAST_RECENTLY_USED_CACHE = "lru_cache"
    """
    Keeps the most recent results of a function.
    """

    OVERRIDE = "override"
    """
    Marks a method as overriding one of a base class.
    """

    STATIC_METHOD = "staticmethod"
    """
    Makes a method take no instance or class as first parameter.
    """

    TOTAL_ORDERING = "total_ordering"
    """
    Fills in the comparison methods a class leaves out.
    """


# %% one signature


@dataclass(frozen=True, slots=True, kw_only=True)
class Signature:
    """
    The parameters a call may pass positionally, in order.
    """

    parameters: tuple[str, ...]
    """
    Their names, after the instance or class a method is bound to.
    """

    positional_only: int = 0
    """
    How many of the first ones can only be passed positionally.
    """

    variadic: bool = False
    """
    Whether further positional arguments are collected, by a ``*`` parameter.
    """

    def accepts(self, *, argument_count: int) -> bool:
        """
        :param argument_count: How many arguments a call passes positionally.
        :return: Whether a parameter takes each of them.
        """
        return self.variadic or argument_count <= len(self.parameters)

    def binds(self, *, first_position: int, keywords: tuple[str, ...]) -> bool:
        """
        :param first_position: The position of the first argument passed by keyword.
        :param keywords: The keywords of the arguments from that position on.
        :return: Whether those are the names of the parameters at those positions.
        """
        return (
            first_position >= self.positional_only
            and self.parameters[first_position : first_position + len(keywords)]
            == keywords
        )


# %% which definitions can be read


@dataclass(frozen=True, kw_only=True)
class DecoratorPolicy:
    """
    Decides which decorated definitions are read as written.
    """

    signature_preserving: frozenset[str] = frozenset(SignaturePreservingDecorator)
    """
    The names of the decorators known to keep what they decorate callable as written.
    """

    def reads(self, *, definition: Definition, definitions: DefinitionIndex) -> bool:
        """
        :param definition: A function, method or class.
        :param definitions: The definitions of the commit *definition* is read from.
        :return: Whether every decorator it carries keeps its parameters as written: a
            known one, or one that commit defines as returning what it decorates or a
            wrapper passing the arguments on.
        """
        return all(
            decorator in self.signature_preserving
            or (
                decorator is not None
                and definitions.decorator_keeps_parameters(
                    name=decorator, decorated=definition
                )
            )
            for decorator in definition.decorators
        )


# %% reading signatures


@dataclass(frozen=True, kw_only=True)
class SignatureReader:
    """
    Reads the signature of calling a definition, through the classes it inherits from.
    """

    definitions: DefinitionIndex
    """
    The commit's definitions, inherited ones looked up in.
    """

    decorators: DecoratorPolicy = DecoratorPolicy()
    """
    Which decorated definitions are read as written.
    """

    def signature_of(self, *, definition: Definition) -> Signature | None:
        """
        :param definition: A function, method or class.
        :return: The signature of calling it, ``None`` when it cannot be read.
        """
        if not self.decorators.reads(
            definition=definition, definitions=self.definitions
        ):
            return None
        if isinstance(definition, ClassDefinition):
            return self.class_signature(definition=definition)
        return self.function_signature(definition=definition)

    @staticmethod
    def function_signature(*, definition: FunctionDefinition) -> Signature | None:
        """
        :param definition: A function or method.
        :return: Its signature, without the instance or class a method is bound to.
        """
        if (
            definition.owner is None
            or SignaturePreservingDecorator.STATIC_METHOD in definition.decorators
        ):
            return Signature(
                parameters=definition.parameters,
                positional_only=definition.positional_only,
                variadic=definition.variadic,
            )
        if not definition.parameters:
            return None
        return Signature(
            parameters=definition.parameters[1:],
            positional_only=max(definition.positional_only - 1, 0),
            variadic=definition.variadic,
        )

    def class_signature(self, *, definition: ClassDefinition) -> Signature | None:
        """
        :param definition: A class.
        :return: The signature of calling it, ``None`` when it cannot be read.
        """
        initializer = definition.method(name=SpecialMethodName.INITIALIZER)
        if initializer is not None:
            return self.signature_of(definition=initializer)
        if definition.customized:
            return None
        if definition.is_dataclass:
            fields = self.fields_of(definition=definition, visited=frozenset())
            if fields is None:
                return None
            return Signature(
                parameters=tuple(
                    field.name for field in fields if not field.keyword_only
                )
            )
        bases = self.relevant_bases(definition=definition)
        if bases is None or len(bases) > 1:
            return None
        if not bases:
            return Signature(parameters=())
        return self.agreed_signature(name=bases[0])

    def agreed_signature(self, *, name: str) -> Signature | None:
        """
        :param name: The name of a function, method or class.
        :return: The signature every definition of it has, ``None`` when there is
            none, when they disagree or when one cannot be read.
        """
        signatures = set(
            self.signature_of(definition=definition)
            for definition in self.definitions.definitions_of(name=name)
        )
        if len(signatures) != 1:
            return None
        return signatures.pop()

    def method_signature(
        self, *, definition: ClassDefinition, name: str
    ) -> Signature | None:
        """
        :param definition: A class defining a method of that name, or a dataclass
            generating its initializer.
        :param name: The method's name.
        :return: The method's signature.
        """
        method = definition.method(name=name)
        if method is None:
            return self.class_signature(definition=definition)
        return self.signature_of(definition=method)

    def attribute_type(
        self, *, class_name: str, attribute: str
    ) -> AnnotatedType | None:
        """
        :param class_name: The name of a class.
        :param attribute: The name of an attribute of its instances.
        :return: What every declaration of the attribute in the class and its ancestors
            declares, ``None`` when there is none or they disagree.
        """
        if not self.definitions.reads_hierarchy_of(name=class_name):
            return None
        classes = list(self.definitions.classes_named(name=class_name))
        declared = {
            declaration.declared_type
            for definition in [
                *classes,
                *self.definitions.ancestors_of(classes=classes),
            ]
            for declaration in definition.attribute_types
            if declaration.name == attribute
        }
        if len(declared) != 1:
            return None
        return declared.pop()

    def attribute_class(self, *, class_name: str, attribute: str) -> str | None:
        """
        :param class_name: The name of a class.
        :param attribute: The name of an attribute of its instances.
        :return: The class of :meth:`attribute_type` when it has no type arguments,
            ``None`` otherwise.
        """
        declared = self.attribute_type(class_name=class_name, attribute=attribute)
        return None if declared is None else declared.plain_class

    @staticmethod
    def defines(*, definition: ClassDefinition, name: str) -> bool:
        """
        :param definition: A class.
        :param name: The name of a method.
        :return: Whether the class defines the method, or generates it as a dataclass's
            initializer.
        """
        return definition.method(name=name) is not None or (
            name == SpecialMethodName.INITIALIZER and definition.is_dataclass
        )

    # %%% dataclass fields

    def fields_of(
        self, *, definition: ClassDefinition, visited: frozenset[str]
    ) -> tuple[DataclassField, ...] | None:
        """
        :param definition: A class.
        :param visited: The classes whose fields are being read, to stop at a cycle.
        :return: The fields a dataclass initializer generated for it takes, inherited
            ones first, ``None`` when they cannot be read.
        """
        bases = self.relevant_bases(definition=definition)
        if bases is None or definition.dataclass_fields is None:
            return None
        fields: dict[str, DataclassField] = {}
        for base in reversed(bases):
            inherited = self.inherited_fields(
                name=base, visited=visited | {definition.name}
            )
            if inherited is None:
                return None
            fields |= {field.name: field for field in inherited}
        fields |= {field.name: field for field in definition.dataclass_fields}
        return tuple(fields.values())

    def inherited_fields(
        self, *, name: str, visited: frozenset[str]
    ) -> tuple[DataclassField, ...] | None:
        """
        :param name: The name of a base class.
        :param visited: The classes whose fields are being read.
        :return: The fields every class of that name agrees on, none for a builtin
            class, which is no dataclass, ``None`` when they disagree or cannot be read.
        """
        if name in visited:
            return None
        definitions = self.definitions.definitions_of(name=name)
        if not definitions and isinstance(vars(builtins).get(name), type):
            return ()
        if not definitions or not all(
            isinstance(definition, ClassDefinition)
            and self.decorators.reads(
                definition=definition, definitions=self.definitions
            )
            for definition in definitions
        ):
            return None
        fields = {
            self.fields_of(definition=definition, visited=visited)
            for definition in definitions
        }
        if len(fields) != 1:
            return None
        return fields.pop()

    @staticmethod
    def relevant_bases(*, definition: ClassDefinition) -> tuple[str, ...] | None:
        """
        :param definition: A class.
        :return: The names of its base classes that may add fields or parameters,
            ``None`` when one is not a plain reference.
        """
        if None in definition.bases:
            return None
        return tuple(base for base in definition.bases if base not in ArgumentlessBase)
