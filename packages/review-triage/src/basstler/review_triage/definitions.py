"""
The functions, methods and classes a commit defines, read once from each file into
small records holding only what deciding a call's binding needs.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from enum import StrEnum

# %% names the reading recognises


class DataclassName(StrEnum):
    """
    The names of the standard library's dataclass machinery a class definition uses.
    """

    MODULE = "dataclasses"
    """
    The module that provides it.
    """

    DECORATOR = "dataclass"
    """
    The decorator that generates a class's initializer from its fields.
    """

    FIELD = "field"
    """
    The function that configures one field.
    """

    KEYWORD_ONLY = "kw_only"
    """
    The option that makes fields keyword-only.
    """

    INITIALIZED = "init"
    """
    The option that decides whether the initializer takes a field, or is generated.
    """

    KEYWORD_ONLY_MARKER = "KW_ONLY"
    """
    The annotation after which every field is keyword-only.
    """

    CLASS_VARIABLE = "ClassVar"
    """
    The annotation of a class attribute that is not a field.
    """


class PropertyDecorator(StrEnum):
    """
    The decorators that make a method an attribute holding what it returns.
    """

    PROPERTY = "property"
    """
    Computes the attribute on every read.
    """

    CACHED_PROPERTY = "cached_property"
    """
    Computes the attribute on the first read and keeps it.
    """


# %% the conventional receiver names


class ReceiverName(StrEnum):
    """
    The names a method's code conventionally refers to what it is called on by.
    """

    INSTANCE = "self"
    """
    The instance an instance method is called on.
    """

    CLASS = "cls"
    """
    The class a class method is called on.
    """

    PARENT = "super"
    """
    The function giving access to the methods a class inherits.
    """


# %% the records


@dataclass(frozen=True, slots=True, kw_only=True)
class Definition(ABC):
    """
    A function, method or class, which a call may refer to by name.
    """

    name: str
    """
    The name it is defined by.
    """

    decorators: tuple[str | None, ...]
    """
    The names its decorators are referred to by, ``None`` for one that is no plain
    reference.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class FunctionDefinition(Definition):
    """
    A function or method, as far as a call's binding depends on it.
    """

    owner: str | None
    """
    The name of the class whose body defines it directly, ``None`` outside a class.
    """

    parameters: tuple[str, ...]
    """
    The names of the parameters an argument can be passed to positionally, in order,
    the instance or class of a method included.
    """

    positional_only: int
    """
    How many of the first parameters can only be passed positionally.
    """

    variadic: bool
    """
    Whether further positional arguments are collected by a ``*`` parameter.
    """

    returns_its_argument: bool
    """
    Whether it is an undecorated function of one parameter that only returns it.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class DataclassField:
    """
    One field a dataclass's generated initializer takes.
    """

    name: str
    """
    The field's name, the initializer's parameter.
    """

    keyword_only: bool
    """
    Whether the parameter can only be passed by keyword.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class AttributeType:
    """
    The class an attribute of a class's instances is declared to hold.
    """

    name: str
    """
    The attribute's name.
    """

    class_name: str | None
    """
    The name of the one class its annotation allows, ``None`` when it allows none or
    several.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class ClassDefinition(Definition):
    """
    A class, as far as a call of it or of its methods depends on it.
    """

    bases: tuple[str | None, ...]
    """
    The names its base classes are referred to by, ``None`` for one that is no plain
    reference.
    """

    customized: bool
    """
    Whether its definition passes keywords, such as a metaclass, that may change how
    it is called.
    """

    methods: tuple[FunctionDefinition, ...]
    """
    The methods its body defines.
    """

    dataclass_fields: tuple[DataclassField, ...] | None
    """
    The fields its standard dataclass decorator generates the initializer from, in
    order, empty when it is no dataclass and ``None`` when they cannot be read.
    """

    is_dataclass: bool
    """
    Whether the standard dataclass decorator generates its initializer.
    """

    attribute_types: tuple[AttributeType, ...]
    """
    The attributes it declares a class for: in its body, on ``self`` in its methods
    or as the return of its properties.
    """

    def method(self, *, name: str) -> FunctionDefinition | None:
        """
        :param name: The name of a method.
        :return: The method of that name the class defines itself, ``None`` when it
            defines none.
        """
        return next((method for method in self.methods if method.name == name), None)
