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


SSH_USER = "git"
"""
The user name every SSH address of GitHub's holds, which gives nobody access.
"""

BEFORE_HOST_CHARACTER = CharacterSet.any_except("/", Separator.WHITESPACE)
"""
A character that may stand between a URL's scheme and its host.
"""

SSH_USER_ALONE = RegularExpression.sequence(
    f"{SSH_USER}@",
    RegularExpression.negative_lookahead(
        piece=RegularExpression.sequence(BEFORE_HOST_CHARACTER.zero_or_more(), "@")
    ),
)
"""
:data:`SSH_USER` with nothing more between it and the host.
"""

CREDENTIAL_PATTERN = RegularExpression.either(
    RegularExpression.sequence(
        RegularExpression.lookbehind(piece="://"),
        RegularExpression.negative_lookahead(piece=SSH_USER_ALONE),
        BEFORE_HOST_CHARACTER.one_or_more(),
        RegularExpression.lookahead(piece="@"),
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

SHORTEST_CREDENTIAL_LENGTH = 20
"""
The fewest characters a credential variable's value is taken for a token with: half a
GitHub token's length, and longer than a placeholder or an ordinary word.
"""


@dataclass(frozen=True, kw_only=True)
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
        :return: The redaction that knows every token the environment holds, leaving out
            values shorter than :data:`SHORTEST_CREDENTIAL_LENGTH`.
        """
        values = (
            (variable.read() or "").strip() for variable in GitHubCredentialVariable
        )
        return cls(
            known_credentials=tuple(
                value for value in values if len(value) >= SHORTEST_CREDENTIAL_LENGTH
            )
        )

    def redacted(self, *, text: str) -> str:
        """
        :param text: Any text.
        :return: The text with :attr:`replacement` in place of each credential.
        """
        for credential in sorted(self.known_credentials, key=len, reverse=True):
            text = text.replace(credential, self.replacement)
        return CREDENTIAL_PATTERN.compiled().sub(self.replacement, text)

    def redacted_command(self, *, command: str) -> str:
        """
        :param command: A command line.
        :return: The command without any credential, each URL naming no user in its
            place, so running it asks for the login of whoever runs it.
        """
        return self.redacted(text=command).replace(f"://{self.replacement}@", "://")
