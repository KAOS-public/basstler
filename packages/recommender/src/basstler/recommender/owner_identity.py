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
from basstler.recommender.priority_policy import PolicySection
from basstler.recommender.private_inputs import PrivateInputs

# %% the file


class RepositoryOfArea(PolicySection):
    """
    A repository of the owner's that no plan covers.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository.
    """

    focus_area_name: str
    """
    The area work in it serves.
    """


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

    commit_names: tuple[str, ...] = ()
    """
    Every name the owner writes commits with, for those of an address not listed.
    """

    session_emails: tuple[str, ...] = ()
    """
    Every address the sessions the owner runs write commits with; such a commit counts
    only for the days of a paper.
    """

    paper_repositories: tuple[Annotated[Repository, RepositoryFullName()], ...] = ()
    """
    The repositories holding the text and the experiments of their papers.
    """

    other_repositories: tuple[RepositoryOfArea, ...] = ()
    """
    The repositories no plan covers whose merged pull requests count all the same.
    """

    @cached_property
    def _written_emails(self) -> frozenset[str]:
        """
        The addresses in lower case.
        """
        return frozenset(email.casefold() for email in self.commit_emails)

    @cached_property
    def _written_names(self) -> frozenset[str]:
        """
        The names in lower case.
        """
        return frozenset(name.casefold() for name in self.commit_names)

    @property
    def is_known(self) -> bool:
        """
        Whether any commit can be told to be the owner's.
        """
        return bool(self.commit_emails or self.commit_names)

    def wrote_any(
        self, *, author_emails: Iterable[str], author_names: Iterable[str]
    ) -> bool:
        """
        :param author_emails: The address each of some commits was written with.
        :param author_names: The name each of them was written with.
        :return: Whether the owner wrote at least one.
        """
        return any(
            email.casefold() in self._written_emails for email in author_emails
        ) or any(name.casefold() in self._written_names for name in author_names)

    def worked_on_paper(self, *, author_email: str, author_name: str) -> bool:
        """
        :param author_email: The address a commit of a paper's repository was written
            with.
        :param author_name: The name it was written with.
        :return: Whether that shows a day the owner spent on it: their own commit, or
            one of a session they ran.
        """
        return self.wrote_any(
            author_emails=(author_email,), author_names=(author_name,)
        ) or author_email.casefold() in {
            email.casefold() for email in self.session_emails
        }
