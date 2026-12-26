"""
Names that are not reported, each for the reason its docstring gives.
"""

from __future__ import annotations

import ast
from os import sep
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, TypedDict, override

from pydantic import BaseModel, Field

from basstler.json_model import ValidatedJSONModel


def whole_words():
    """
    Words holding the letters of an abbreviation.
    """
    argument = environment = director = 1
    reposition = number = argument + environment + director
    return reposition + number


def left_out_words(params, pr_number, src_path, config_dict, regex, args):
    """
    Normal words and terms the list leaves out.
    """
    return params, pr_number, src_path, config_dict, regex, args


def collecting(*arg, **kw):
    """
    Parameters collecting the remaining arguments.
    """
    return arg, kw


def used_names(value):
    """
    Names another chose: keywords of a call and attributes read or written.
    """
    value.cfg = dict(msg=value.env)
    return sep, value.dir


@dataclass
class Base:
    """
    Declares the names its subclasses repeat.
    """

    env: str = ""  # violation

    def load_cfg(  # violation
        self,
        cfg,  # violation
    ):
        """
        A method.
        """
        return cfg


@dataclass
class Derived(Base):
    """
    Repeats the names of its base.
    """

    env: str = "other"

    @override
    def load_cfg(self, cfg):
        return cfg


class Visitor(ast.NodeTransformer):
    """
    A base from a library declares the method.
    """

    def generic_visit(self, node):
        return node


class Lookup(Mapping):
    """
    Parameters of a dunder method follow its protocol.
    """

    def __getitem__(self, idx):
        return idx

    def __exit__(self, exc_type, exc, traceback):
        return None

    def __iter__(self):
        return iter(())

    def __len__(self):
        return 0


class Payload(ValidatedJSONModel):
    """
    Fields spelled as the keys of what it parses.
    """

    repo: str
    owner_dir: Annotated[str, Field(alias="ownerDir")]  # violation


class Parsed(BaseModel):
    """
    Keys of a payload another library parses.
    """

    repo: str


class Typed(TypedDict):
    """
    Keys of a dictionary.
    """

    repo: str


class Built:
    """
    A class method a subclass overrides.
    """

    @classmethod
    def build(cls, val):  # violation
        """
        A method.
        """
        return val


class Rebuilt(Built):
    """
    Repeats the parameter of the class method.
    """

    @classmethod
    def build(cls, val):
        return val
