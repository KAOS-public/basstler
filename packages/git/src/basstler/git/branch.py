"""
A git branch, the base of every branch the package handles.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.git.repository import GitRepository
from basstler.git_vocabulary.reference import ReferenceNamespace

# %% the branch


@dataclass(frozen=True, kw_only=True)
class Branch[RepositoryType: GitRepository]:
    """
    A named branch of one git repository.
    """

    repository: RepositoryType
    """
    The repository the branch belongs to.
    """

    name: str
    """
    The branch's name, without the namespace it is kept under.
    """

    @property
    def reference(self) -> str:
        """
        :return: The full reference the branch is kept under.
        """
        return f"{ReferenceNamespace.BRANCHES}/{self.name}"
