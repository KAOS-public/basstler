"""
Leaving credentials out of text shown to a user, such as an error naming a remote's URL.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.environment import GitHubCredentialVariable
from basstler.regular_expression import (
    CharacterClass,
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


class CredentialParameterWord(StrEnum):
    """
    What the name of a URL parameter holding a credential contains, in either case.
    """

    TOKEN = "token"
    """
    A token, as in ``access_token``.
    """

    SECRET = "secret"
    """
    A shared secret, as in ``client_secret``.
    """

    PASSWORD = "pass"
    """
    A password, however far it is spelled out.
    """

    KEY = "key"
    """
    A key, as in ``api_key``.
    """

    SIGNATURE = "sig"
    """
    The signature of an address that gives access by itself.
    """

    AUTHORIZATION = "auth"
    """
    An authorization, as in ``oauth``.
    """

    CREDENTIAL = "credential"
    """
    A credential of any kind.
    """


class CredentialParameterPart(StrEnum):
    """
    The parts of :data:`CREDENTIAL_PARAMETER` a redaction keeps.
    """

    NAME = "name"
    """
    Everything before the parameter's value.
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

USER_NAME = CharacterSet.any_except("/:@\"'`", Separator.WHITESPACE).zero_or_more()
"""
The user name before a password, empty when there is none.
"""

PASSWORD_AFTER_USER_NAME = RegularExpression.sequence(
    ":",
    RegularExpression.negative_lookahead(piece="//"),
    CharacterClass.NON_WHITESPACE.one_or_more(),
)
"""
A password of any characters, up to the last place in the word the rest lets it end.
"""

USER_BEFORE_HOST_AND_PATH = RegularExpression.sequence(
    RegularExpression.negative_lookbehind(
        piece=CharacterSet.any_except("\"'`=(<,", Separator.WHITESPACE)
    ),
    USER_NAME,
    PASSWORD_AFTER_USER_NAME,
    RegularExpression.lookahead(
        piece=RegularExpression.sequence(
            "@",
            CharacterSet.any_except("/:@", Separator.WHITESPACE).one_or_more(),
            ":",
            CharacterClass.NON_WHITESPACE,
        )
    ),
)
"""
The user and password of an address without a scheme, as ``host:path`` is.
"""

PARAMETER_NAME_CHARACTER = CharacterSet.any_except("=?&#", Separator.WHITESPACE)
"""
A character of a URL parameter's name.
"""

CREDENTIAL_PARAMETER_NAME = RegularExpression.sequence(
    CharacterSet.any_of("?&"),
    PARAMETER_NAME_CHARACTER.zero_or_more(shortest=True),
    RegularExpression.either(*CredentialParameterWord).case_insensitive(),
    PARAMETER_NAME_CHARACTER.zero_or_more(),
    "=",
)
"""
The start of a URL parameter holding a credential, up to its value.
"""

CREDENTIAL_PARAMETER = RegularExpression.sequence(
    CREDENTIAL_PARAMETER_NAME.captured_as(group=CredentialParameterPart.NAME),
    CharacterSet.any_except('&#`"', Separator.WHITESPACE).one_or_more(),
)
"""
A URL parameter holding a credential.
"""

CREDENTIAL_PATTERN = RegularExpression.either(
    RegularExpression.sequence(
        RegularExpression.lookbehind(piece="://"),
        USER_NAME,
        PASSWORD_AFTER_USER_NAME,
        RegularExpression.lookahead(piece="@"),
    ),
    USER_BEFORE_HOST_AND_PATH,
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
What stands before an address's host, or a token GitHub issued.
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
        text = CREDENTIAL_PARAMETER.compiled().sub(
            lambda parameter: (
                f"{parameter[CredentialParameterPart.NAME]}{self.replacement}"
            ),
            text,
        )
        return CREDENTIAL_PATTERN.compiled().sub(self.replacement, text)

    def redacted_command(self, *, command: str) -> str:
        """
        :param command: A command line.
        :return: The command without any credential, each address naming no user in its
            place, so running it asks for the login of whoever runs it.
        """
        return self.redacted(text=command).replace(f"{self.replacement}@", "")
