"""
A git commit, named by its object hash.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.git.revision import Revision

# %% the commit


@dataclass(frozen=True, kw_only=True)
class GitCommit(Revision):
    """
    One commit of a git repository.
    """

    object_hash: str
    """
    The commit's full object hash.
    """

    def __str__(self) -> str:
        return self.object_hash
