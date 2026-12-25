"""
Values that are no plain text standing for a concept, or whose type another chose.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import cached_property
from typing import TypedDict

from pydantic import AliasPath, ConfigDict, Field
from pydantic.alias_generators import to_camel

from basstler.class_property import classproperty
from basstler.git.branch import Branch
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.remote import Remote
from basstler.json_model import ValidatedJSONModel


def rename(branch: Branch, branch_name: str, commits: list[str], checkout: str) -> None:
    """
    An object, a name that says which text it is, several, and no listed concept.
    """
    print(branch, branch_name, commits, checkout)


def parse(repository: str) -> Remote:
    """
    The text is what the object is made from.
    """
    return Remote(git=GitCommandRunner(), location=repository)


def resolve(commit: str) -> GitCommit:
    """
    The text is what the object is made from.
    """
    return GitCommit(object_hash=commit)


class Payload(ValidatedJSONModel):
    """
    A field the payload names.
    """

    branch: str
    """
    The key is the field's name.
    """


def follow(branch: str, repository: Remote) -> None:
    """
    The text is what an object of the generic class is made from.
    """
    print(Branch[Remote](repository=repository, name=branch))


class CamelPayload(ValidatedJSONModel, config=ConfigDict(alias_generator=to_camel)):
    """
    A field whose generated key is its name.
    """

    branch: str
    """
    The key.
    """


def resolve_stripped(commit: str) -> None:
    """
    The text, tidied, is what the object is made from.
    """
    print(GitCommit(object_hash=commit.strip()))


class Row(TypedDict):
    """
    A dictionary's keys.
    """

    branch: str
    """
    The key.
    """


class Reader(ABC):
    """
    Chooses the signature its subclasses share.
    """

    @abstractmethod
    def read(self, branch: str) -> None:  # violation
        """
        Read it.
        """


class FileReader(Reader):
    """
    Takes what its base chose.
    """

    def read(self, branch: str) -> None:
        print(branch)


@dataclass(frozen=True, kw_only=True)
class TrackedBranch(Branch[Remote]):
    """
    A kind of the listed class, made from text.
    """

    @classmethod
    def from_text(cls, *, branch: str) -> None:
        """
        Read it.
        """


class PathPayload(ValidatedJSONModel):
    """
    A field whose alias path is its name.
    """

    branch: str = Field(validation_alias=AliasPath("branch"))
    """
    The key.
    """


class Computing:
    """
    Declares properties its subclasses redeclare.
    """

    @cached_property
    def branch(self) -> int:
        """
        Read once.
        """
        return 0

    @classproperty
    def repository(cls) -> int:
        """
        Read on the class.
        """
        return 0


class Overriding(Computing):
    """
    Redeclares what its base named.
    """

    branch: str = ""
    """
    The base's name.
    """

    repository: str = ""
    """
    The base's name.
    """
