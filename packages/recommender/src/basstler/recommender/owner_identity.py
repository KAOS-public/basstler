"""
Which commits and merged pull requests are the owner's, and where they write their
papers.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from functools import cached_property
from typing import Annotated

from pydantic import ConfigDict

from basstler.github.account import GitHubAccount
from basstler.github.repository import Repository
from basstler.github.rest_models import CommitAuthor
from basstler.github.wire_form import RepositoryFullName
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import PolicySection
from basstler.recommender.private_inputs import PrivateInputs

# %% whose merge it is


class MergeCredit(StrEnum):
    """
    Whose work a merged pull request is, by who opened it and who wrote its commits.
    """

    OWN_COMMIT = "own-commit"
    """
    The owner's, who wrote at least one of its commits.
    """

    SESSION_COMMITS = "session-commits"
    """
    The owner's, though only an assistant in their sessions wrote commits of it.
    """

    SOMEBODY_ELSE = "somebody-else"
    """
    Not the owner's.
    """

    @property
    def is_counted(self) -> bool:
        """
        Whether it counts as work of the owner.
        """
        return self is not MergeCredit.SOMEBODY_ELSE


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

    accounts: tuple[str, ...] = ()
    """
    The login of every GitHub account the owner opens pull requests with; while none is
    named, a merge counts by its commits alone.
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
    Every address an assistant writes commits with in the sessions the owner runs.

    Such a commit counts for the days of a paper, and for a merge the owner opened.
    """

    session_names: tuple[str, ...] = ()
    """
    Every name an assistant writes commits with, for those of an address not listed.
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

    @cached_property
    def _session_emails(self) -> frozenset[str]:
        """
        The addresses of the sessions in lower case.
        """
        return frozenset(email.casefold() for email in self.session_emails)

    @cached_property
    def _session_names(self) -> frozenset[str]:
        """
        The names of the sessions in lower case.
        """
        return frozenset(name.casefold() for name in self.session_names)

    @property
    def is_known(self) -> bool:
        """
        Whether any commit can be told to be the owner's.
        """
        return bool(self.commit_emails or self.commit_names)

    def wrote(self, *, author: CommitAuthor) -> bool:
        """
        :param author: Whom git names as the author of a commit.
        :return: Whether that is the owner, whose name an assistant's address never has.
        """
        email = author.email.casefold()
        if email in self._written_emails:
            return True
        return (
            author.name.casefold() in self._written_names
            and email not in self._session_emails
        )

    def wrote_in_session(self, *, author: CommitAuthor) -> bool:
        """
        :param author: Whom git names as the author of a commit.
        :return: Whether that is an assistant in a session the owner ran.
        """
        return (
            author.email.casefold() in self._session_emails
            or author.name.casefold() in self._session_names
        )

    def is_opened_by_another(self, *, opener: GitHubAccount | None) -> bool:
        """
        :param opener: Who opened a pull request, ``None`` when nothing says.
        :return: Whether that is known to be none of :attr:`accounts`.
        """
        return (
            opener is not None
            and bool(self.accounts)
            and not any(
                opener.is_same_account(other=GitHubAccount(login=login))
                for login in self.accounts
            )
        )

    def credit_of(
        self, *, opener: GitHubAccount | None, authors: Iterable[CommitAuthor]
    ) -> MergeCredit:
        """
        :param opener: Who opened a merged pull request, ``None`` when nothing says.
        :param authors: Whom git names as the authors of its commits.
        :return: Whose work it is. While it is not known who opened it, or no account of
            the owner is named, only their own commit makes it theirs.
        """
        if self.is_opened_by_another(opener=opener):
            return MergeCredit.SOMEBODY_ELSE
        is_opener_judged = opener is not None and bool(self.accounts)
        every_author = tuple(authors)
        if any(self.wrote(author=author) for author in every_author):
            return MergeCredit.OWN_COMMIT
        if is_opener_judged and any(
            self.wrote_in_session(author=author) for author in every_author
        ):
            return MergeCredit.SESSION_COMMITS
        return MergeCredit.SOMEBODY_ELSE

    def worked_on_paper(self, *, author: CommitAuthor) -> bool:
        """
        :param author: Whom git names as the author of a commit of a paper's repository.
        :return: Whether that shows a day the owner spent on it: their own commit, or
            one of a session they ran.
        """
        return self.wrote(author=author) or self.wrote_in_session(author=author)
