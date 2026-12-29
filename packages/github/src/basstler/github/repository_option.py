"""
A GitHub repository given on the command line as ``owner/name``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from cyclopts import Parameter, Token
from krrood.patterns.called_positionally import called_positionally

from basstler.github.repository import Repository

# %% converting the value


@dataclass(frozen=True, kw_only=True)
class RepositoryConverter:
    """
    Converts what the command line was given for a repository option into repositories.
    """

    @called_positionally
    @staticmethod
    def convert_one(_: type, tokens: tuple[Token, ...]) -> Repository:
        """
        :param tokens: The one token given for the option.
        :return: The repository it names.
        :raises MalformedRepositoryError: If the value is not ``owner/name``.
        """
        return Repository.parse(text=tokens[0].value)

    @called_positionally
    @staticmethod
    def convert_each(_: type, tokens: tuple[Token, ...]) -> tuple[Repository, ...]:
        """
        :param tokens: One token for each time the option was given.
        :return: The repositories they name, in the order given.
        :raises MalformedRepositoryError: If a value is not ``owner/name``.
        """
        return tuple(Repository.parse(text=token.value) for token in tokens)


# %% the parameters

RepositoryArgument = Annotated[
    Repository,
    Parameter(
        converter=RepositoryConverter.convert_one, n_tokens=1, accepts_keys=False
    ),
]
"""
An ``owner/name`` repository given on the command line.
"""

RepositoryOption = Annotated[
    Repository | None,
    Parameter(
        converter=RepositoryConverter.convert_one, n_tokens=1, accepts_keys=False
    ),
]
"""
An optional ``owner/name`` repository given on the command line.
"""

RepositoryArguments = Annotated[
    tuple[Repository, ...],
    Parameter(
        converter=RepositoryConverter.convert_each, n_tokens=1, accepts_keys=False
    ),
]
"""
``owner/name`` repositories given by repeating one option on the command line.
"""
