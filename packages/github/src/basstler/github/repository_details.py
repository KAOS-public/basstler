"""
What GitHub's repository resource says about a repository.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import Field

from basstler.git.branch import Branch
from basstler.github.permission_level import PermissionLevel
from basstler.github.pull_request_state import ForkLineage
from basstler.github.repository import HasRepository, Repository
from basstler.github.repository_resources import RepositoryRead
from basstler.github.wire_form import BranchName, RepositoryDefaultBranch, WireForm
from basstler.json_model import ObjectReader, ValidatedJSONModel

# %% the repository a fork was forked from


@dataclass(frozen=True, kw_only=True)
class ForkParent:
    """
    The repository a fork was forked from, as the fork's resource describes it.
    """

    default_branch: Branch[Repository]
    """
    The parent's default branch.
    """

    is_private: bool | None
    """
    Whether only the people and tokens granted access can read the parent, ``None`` when
    the resource does not say.
    """


@dataclass(frozen=True, kw_only=True)
class ForkParentForm(WireForm[ForkParent], ObjectReader):
    """
    A fork's parent, written as the repository resource that names it.
    """

    @property
    def read_keys(self) -> frozenset[str]:
        return RepositoryDefaultBranch().read_keys | {"private"}

    def read(self, *, value: Any, read: HasRepository | None) -> ForkParent:
        return ForkParent(
            default_branch=RepositoryDefaultBranch().read(value=value, read=read),
            is_private=value.get("private"),
        )

    def write(self, *, owned: ForkParent) -> dict[str, Any]:
        written = RepositoryDefaultBranch().write(owned=owned.default_branch)
        if owned.is_private is None:
            return written
        return written | {"private": owned.is_private}


# %% the repository resource


class AccountRole(ValidatedJSONModel):
    """
    The requesting account's role in a repository, as its resource gives it.
    """

    is_admin: Annotated[bool, Field(alias="admin")] = False
    """
    Whether the account administers the repository.
    """

    may_push: Annotated[bool, Field(alias="push")] = False
    """
    Whether the account may push to the repository.
    """

    may_pull: Annotated[bool, Field(alias="pull")] = False
    """
    Whether the account may read the repository.
    """

    @property
    def contents_access(self) -> PermissionLevel | None:
        """
        What the account may do with the repository's files and branches, ``None`` when
        it may do neither.
        """
        if self.may_push:
            return PermissionLevel.WRITE
        if self.may_pull:
            return PermissionLevel.READ
        return None


class RepositoryDetails(ValidatedJSONModel):
    """
    One repository, as its REST resource describes it.
    """

    default_branch: Annotated[Branch[Repository], BranchName()]
    """
    The branch pull requests target unless told otherwise.
    """

    is_fork: Annotated[bool, Field(alias="fork")]
    """
    Whether it is a fork, whose default branch follows its upstream's.
    """

    is_private: Annotated[bool, Field(alias="private")]
    """
    Whether only the people and tokens granted access can read it.
    """

    parent: Annotated[ForkParent | None, ForkParentForm()] = None
    """
    The repository it was forked from, ``None`` when it is no fork.
    """

    account_role: Annotated[AccountRole, Field(alias="permissions")] = AccountRole()
    """
    The requesting account's role; none at all when the request was anonymous.
    """

    @property
    def lineage(self) -> ForkLineage | None:
        """
        What the repository was forked from, ``None`` unless it is a fork.
        """
        if self.parent is None:
            return None
        return ForkLineage(
            upstream_repository=self.parent.default_branch.repository,
            upstream_default_branch=self.parent.default_branch.name,
            fork_default_branch=self.default_branch.name,
        )


# %% reading it


@dataclass(frozen=True, kw_only=True)
class RepositoryDetailsRead(RepositoryRead[RepositoryDetails]):
    """
    Reads a repository's own resource.
    """

    @property
    def path(self) -> str:
        return self.repository.api_path
