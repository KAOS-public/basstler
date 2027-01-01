"""
Classes of every declared kind, next to those that are of none.
"""

from __future__ import annotations

import dataclasses
from abc import ABC, ABCMeta, abstractmethod
from dataclasses import dataclass
from enum import Enum, StrEnum
from http.server import BaseHTTPRequestHandler
from typing import NamedTuple

import pydantic
from krrood.patterns.interface import Interface
from krrood.patterns.mixin import Mixin

from basstler.json_model import ValidatedJSONModel


@dataclass(frozen=True, kw_only=True)
class Decorated:
    value: int


@dataclasses.dataclass
class DecoratedThroughItsModule:
    value: int


class Readable(Interface):
    @abstractmethod
    def read(self) -> str: ...


class Loud(Mixin):
    def shout(self) -> str:
        return "!"


class Color(Enum):
    RED = 1


class Word(StrEnum):
    HELLO = "hello"


class Payload(ValidatedJSONModel):
    value: int


class PayloadChild(Payload):
    other: int


class Model(pydantic.BaseModel):
    value: int


@pydantic.dataclasses.dataclass
class PydanticDataclass:
    value: int


class Pair(NamedTuple):
    first: int


class Handler(BaseHTTPRequestHandler):
    pass


class HandlerChild(Handler):
    pass


class HandlerWithOwnBase(Decorated, BaseHTTPRequestHandler):
    pass


class Registering(type):
    pass


class RegisteringChild(Registering):
    pass


class AbstractRegistering(ABCMeta):
    pass


class Registered(metaclass=Registering):  # violation
    pass


class DescribesItself:
    def describe(self) -> str:
        return str(self)


class DescribedColor(DescribesItself, StrEnum):
    RED = "red"


class MakesDataclasses:  # violation
    def __init_subclass__(cls) -> None:
        dataclass(cls)


class MadeDataclass(MakesDataclasses):
    value: int


class Plain:  # violation
    value = 1


class Abstract(ABC):  # violation
    @abstractmethod
    def read(self) -> str: ...


class SubclassOfDataclass(Decorated):  # violation
    pass


class ImplementsInterface(Readable):  # violation
    def read(self) -> str:
        return ""


class InheritsMixin(  # violation
    Loud,
):
    pass


class Box[Content]:  # violation
    pass


class Outer:  # violation
    class Inner:  # violation
        pass

    class InnerEnum(Enum):
        RED = 1


def build() -> type:
    class Local:  # violation
        pass

    return Local
