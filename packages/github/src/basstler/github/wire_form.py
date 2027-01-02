"""
The forms GitHub's payloads write a repository or a thing it owns in - a branch, a pull
request - each read into the model of what it names and written back from it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from types import UnionType
from typing import Any, Union, get_args, get_origin

from pydantic import GetCoreSchemaHandler, ValidationInfo
from pydantic_core import core_schema

from basstler.git.branch import Branch
from basstler.git.commit import GitCommit
from basstler.git_reference import ReferenceNamespace
from basstler.github.exceptions import RepositoryUnknown
from basstler.github.repository import HasRepository, PullRequestReference, Repository
from basstler.json_model import ObjectReader

UNION_ORIGINS = (Union, UnionType)
"""
What a union type, ``X | None`` included, reports as its origin.
"""

# %% the form


@dataclass(frozen=True, kw_only=True)
class WireForm[ValueType](ABC):
    """
    A field annotation reading a repository or a thing it owns from the form a payload
    writes it in, and writing it back in that form.
    """

    @abstractmethod
    def read(self, *, value: Any, read: HasRepository | None) -> ValueType:
        """
        :param value: The thing as the payload writes it.
        :param read: The read that was served the payload, ``None`` when there is none.
        :return: The thing.
        """

    @abstractmethod
    def write(self, *, owned: ValueType) -> Any:
        """
        :param owned: The thing.
        :return: It, as the payload writes it.
        """

    @property
    def written_schema(self) -> core_schema.CoreSchema:
        """
        What :meth:`write` gives, as a model's JSON schema describes it; anything unless
        the form says more.
        """
        return core_schema.any_schema()

    def __get_pydantic_core_schema__(
        self, source: type[Any], handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        """
        :param source: The field's type.
        :param handler: Builds pydantic's own schema for a type.
        :return: How pydantic reads and writes the field: :meth:`read` and
            :meth:`write`, a missing value left as ``None`` and a built one as it is.
        """
        alternatives = get_args(source) if get_origin(source) in UNION_ORIGINS else ()
        value_types = tuple(
            get_origin(alternative) or alternative
            for alternative in alternatives or (source,)
        )

        def read_field(value: Any, information: ValidationInfo) -> ValueType | None:
            """
            :return: *value* read from its wire form, or unchanged when it is ``None``
            or already of the value type.
            """
            if value is None or isinstance(value, value_types):
                return value
            return self.read(value=value, read=information.context)

        return core_schema.with_info_plain_validator_function(
            read_field,
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda owned: self.write(owned=owned),
                when_used="unless-none",
                return_schema=self.written_schema,
            ),
        )


# %% a branch of the repository read


@dataclass(frozen=True, kw_only=True)
class ReadRepositoryBranchForm(WireForm[Branch[Repository]], ABC):
    """
    A form naming a branch of the repository the payload was read from, by text alone.
    """

    @abstractmethod
    def name_in(self, *, text: str) -> str:
        """
        :param text: The branch as the payload writes it.
        :return: The branch's name.
        """

    def read(self, *, value: Any, read: HasRepository | None) -> Branch[Repository]:
        name = self.name_in(text=value)
        if read is None:
            raise RepositoryUnknown(owned_text=name)
        return Branch(repository=read.repository, name=name)


@dataclass(frozen=True, kw_only=True)
class BranchName(ReadRepositoryBranchForm):
    """
    A branch written as its bare name, ``main``.
    """

    def name_in(self, *, text: str) -> str:
        return text

    def write(self, *, owned: Branch[Repository]) -> str:
        return owned.name


@dataclass(frozen=True, kw_only=True)
class BranchFullReference(ReadRepositoryBranchForm):
    """
    A branch written as the full reference it is kept under, ``refs/heads/main``.
    """

    def name_in(self, *, text: str) -> str:
        return text.removeprefix(f"{ReferenceNamespace.BRANCHES}/")

    def write(self, *, owned: Branch[Repository]) -> str:
        return owned.reference


# %% a branch of a repository the payload names


@dataclass(frozen=True, kw_only=True)
class RepositoryDefaultBranch(WireForm[Branch[Repository]], ObjectReader):
    """
    A repository's default branch, written as the repository resource that names it.
    """

    @property
    def read_keys(self) -> frozenset[str]:
        return frozenset({"full_name", "default_branch"})

    def read(self, *, value: Any, read: HasRepository | None) -> Branch[Repository]:
        return Branch(
            repository=Repository.parse(text=value["full_name"]),
            name=value["default_branch"],
        )

    def write(self, *, owned: Branch[Repository]) -> dict[str, str]:
        return {
            "full_name": owned.repository.full_name,
            "default_branch": owned.name,
        }


# %% a pull request of the repository read


@dataclass(frozen=True, kw_only=True)
class PullRequestNumber(WireForm[PullRequestReference]):
    """
    A pull request of the repository the payload was read from, written as its number.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> PullRequestReference:
        if read is None:
            raise RepositoryUnknown(owned_text=f"#{value}")
        return PullRequestReference(repository=read.repository, number=value)

    def write(self, *, owned: PullRequestReference) -> int:
        return owned.number


# %% a repository named by its full name


@dataclass(frozen=True, kw_only=True)
class RepositoryFullName(WireForm[Repository]):
    """
    A repository written as its full name, ``owner/name``.
    """

    @property
    def written_schema(self) -> core_schema.CoreSchema:
        """
        :attr:`WireForm.written_schema`: a text.
        """
        return core_schema.str_schema()

    def read(self, *, value: Any, read: HasRepository | None) -> Repository:
        return Repository.parse(text=value)

    def write(self, *, owned: Repository) -> str:
        return owned.full_name


# %% a commit named by its object hash


@dataclass(frozen=True, kw_only=True)
class CommitObjectHash(WireForm[GitCommit]):
    """
    A commit written as its full object hash.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> GitCommit:
        return GitCommit(object_hash=value)

    def write(self, *, owned: GitCommit) -> str:
        return owned.object_hash
