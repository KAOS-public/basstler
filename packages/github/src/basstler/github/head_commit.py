"""
The commit something about a pull request was read or judged at.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from basstler.git.commit import GitCommit
from basstler.github.wire_form import CommitObjectHash


@dataclass(frozen=True, kw_only=True)
class HasHeadCommit:
    """
    Something that holds for one commit of a pull request.
    """

    head_commit: Annotated[
        GitCommit | None,
        CommitObjectHash(),
        Field(exclude_if=lambda given: given is None),
    ] = None
    """
    The last commit of the pull request then, ``None`` when nothing says.
    """
