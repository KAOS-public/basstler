"""
Which commits are the owner's, and where they write their papers.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cached_property
from typing import Annotated

from pydantic import ConfigDict

from basstler.github.repository import Repository
from basstler.github.wire_form import RepositoryFullName
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.private_inputs import PrivateInputs

# %% the file


class OwnerIdentity(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.OWNER.name)
):
    """
    Whose work is counted, nobody known while there is no file.
    """

    commit_emails: tuple[str, ...] = ()
    """
    Every address the owner writes commits with.
    """

    paper_repositories: tuple[Annotated[Repository, RepositoryFullName()], ...] = ()
    """
    The repositories holding the text and the experiments of their papers.
    """

    @cached_property
    def _written_emails(self) -> frozenset[str]:
        """
        The addresses in lower case.
        """
        return frozenset(email.casefold() for email in self.commit_emails)

    def wrote_any(self, *, author_emails: Iterable[str]) -> bool:
        """
        :param author_emails: Who wrote each of some commits.
        :return: Whether the owner wrote at least one.
        """
        return any(email.casefold() in self._written_emails for email in author_emails)
