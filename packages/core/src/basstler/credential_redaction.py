"""
Leaving credentials out of text shown to a user, such as an error naming a remote's URL.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.environment import GitHubCredentialVariable
from basstler.regular_expression import (
    CharacterRange,
    CharacterSet,
    RegularExpression,
    Separator,
)

# %% what a credential looks like


class GitHubTokenPrefix(StrEnum):
    """
    What GitHub starts every token it issues with, by the token's kind.
    """

    PERSONAL = "ghp_"
    """
    A classic personal access token.
    """

    FINE_GRAINED = "github_pat_"
    """
    A fine-grained personal access token.
    """

    OAUTH = "gho_"
    """
    An OAuth app's token, as ``gh`` logs in with.
    """

    USER_TO_SERVER = "ghu_"
    """
    A GitHub App's token acting for a user.
    """

    SERVER_TO_SERVER = "ghs_"
    """
    A GitHub App's installation token, as Actions gives a job.
    """

    REFRESH = "ghr_"
    """
    A GitHub App's refresh token.
    """


CREDENTIAL_PATTERN = RegularExpression.either(
    RegularExpression.sequence(
        RegularExpression.lookbehind("://"),
        CharacterSet.any_except("/", Separator.WHITESPACE).one_or_more(),
        RegularExpression.lookahead("@"),
    ),
    RegularExpression.sequence(
        RegularExpression.either(*GitHubTokenPrefix),
        CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "_.-").one_or_more(),
    ),
)
"""
What stands between a URL's scheme and its host, or a token GitHub issued.
"""


# %% the redaction


@dataclass(frozen=True)
class CredentialRedaction:
    """
    Replaces every credential in a text.
    """

    known_credentials: tuple[str, ...]
    """
    Credentials to replace whatever they look like.
    """

    replacement: str = "***"
    """
    What stands in a credential's place.
    """

    @classmethod
    def from_environment(cls) -> CredentialRedaction:
        """
        :return: The redaction that knows every token the environment holds.
        """
        values = (variable.read() for variable in GitHubCredentialVariable)
        return cls(tuple(value for value in values if value))

    def redacted(self, text: str) -> str:
        """
        :param text: Any text.
        :return: The text with :attr:`replacement` in place of each credential.
        """
        for credential in self.known_credentials:
            text = text.replace(credential, self.replacement)
        return CREDENTIAL_PATTERN.compiled().sub(self.replacement, text)
