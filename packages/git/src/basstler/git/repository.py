"""
A git repository, the owner every branch belongs to.
"""

from __future__ import annotations

from abc import abstractmethod

from krrood.patterns.interface import Interface

# %% the repository


class GitRepository(Interface):
    """
    A git repository, which every branch belongs to.
    """

    @property
    @abstractmethod
    def url(self) -> str:
        """
        The URL the repository is fetched from and pushed to.
        """
