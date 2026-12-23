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
    What the name of a URL parameter holding a credential contains, in either case, with
    no further letter after it but a plural's.
    """

    TOKEN = "token"
    """
    A token, as in ``access_token``.
    """

    SECRET = "secret"
    """
    A shared secret, as in ``client_secret``.
    """

    PASSWORD = "password"
    """
    A password.
    """

    SIGNATURE = "signature"
    """
    The signature of an address that gives access by itself.
    """

    CREDENTIAL = "credential"
    """
    A credential of any kind.
    """

    AUTHORIZATION = "authorization"
    """
    An authorization.
    """

    SHORT_AUTHORIZATION = "auth"
    """
    An authorization, shortened, as in ``oauth``.
    """

    API_KEY = "apikey"
    """
    A key to an interface, its words run together.
    """

    ACCESS_KEY = "accesskey"
    """
    A key to an account, its words run together.
    """


class CredentialParameterWholeWord(StrEnum):
    """
    The words that name a credential only with no letter before them either, since
    ordinary words end in them.
    """

    KEY = "key"
    """
    A key, as in ``api_key``.
    """

    SIGNATURE = "sig"
    """
    A signature, shortened.
    """

    PASSWORD = "pass"
    """
    A password, shortened.
    """

    PASSWORD_LIKE_THE_COMMAND = "passwd"
    """
    A password, spelled as the command that sets it.
    """

    PASSWORD_WITHOUT_VOWELS = "pwd"
    """
    A password, shortened to its consonants.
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

ADDRESS_CHARACTER = CharacterSet.any_except("\"'`", Separator.WHITESPACE)
"""
A character of an address, whatever quotes or spaces surround it.
"""

BEFORE_AT_SIGN_CHARACTER = CharacterSet.any_except("@\"'`", Separator.WHITESPACE)
"""
A character of an address that is no ``@``.
"""

SEGMENT_CHARACTER = CharacterSet.any_except("/@\"'`", Separator.WHITESPACE)
"""
A character of an address that is neither an ``@`` nor a slash.
"""

NAME_CHARACTER = CharacterSet.any_except("/:@[=(<,\"'`", Separator.WHITESPACE)
"""
A character of a user name or a host.
"""

USER_AND_COLON = RegularExpression.sequence(
    NAME_CHARACTER.zero_or_more(),
    ":",
    RegularExpression.negative_lookahead(piece="//"),
)
"""
What stands before a password; the user name may be empty.
"""

HOST_WITH_DOT = RegularExpression.sequence(
    CharacterSet.any_except("/:@.\"'`", Separator.WHITESPACE).one_or_more(),
    ".",
    CharacterSet.any_except("/:@\"'`", Separator.WHITESPACE).one_or_more(),
)
"""
A host name no other part of an address is easily taken for.
"""

UP_TO_AT_SIGN = RegularExpression.sequence(
    RegularExpression.negative_lookahead(
        piece=RegularExpression.sequence(
            BEFORE_AT_SIGN_CHARACTER.zero_or_more(shortest=True), "://"
        )
    ),
    BEFORE_AT_SIGN_CHARACTER.zero_or_more(),
    RegularExpression.lookahead(piece="@"),
)
"""
The text before the next ``@``, holding no start of another address.
"""

UP_TO_LATER_AT_SIGN = RegularExpression.sequence("@", UP_TO_AT_SIGN)
"""
An ``@`` and the text before the one after it.
"""

PASSWORD_WITH_SLASH = RegularExpression.sequence(
    RegularExpression.lookbehind(piece="://"),
    USER_AND_COLON,
    RegularExpression.negative_lookahead(
        piece=RegularExpression.sequence(
            CharacterClass.DIGIT.zero_or_more(), CharacterSet.any_of("/?#")
        )
    ),
    SEGMENT_CHARACTER.zero_or_more(),
    RegularExpression.lookahead(piece="/"),
    UP_TO_AT_SIGN,
)
"""
A user and a password that reaches past a slash; a number before the slash is a port.
"""

PASSWORD_WITH_AT_SIGN_AND_SLASH = RegularExpression.sequence(
    RegularExpression.lookbehind(piece="://"),
    USER_AND_COLON,
    CharacterSet.any_except("/\"'`", Separator.WHITESPACE).zero_or_more(),
    "@",
    SEGMENT_CHARACTER.zero_or_more(),
    RegularExpression.lookahead(piece="/"),
    UP_TO_AT_SIGN,
    UP_TO_LATER_AT_SIGN.zero_or_more(),
    RegularExpression.lookahead(
        piece=RegularExpression.sequence("@", HOST_WITH_DOT, CharacterSet.any_of("/:"))
    ),
)
"""
A user and all up to a later ``@``, past a slash, that what looks like a host follows.
"""

ADDRESS_WITH_UNCLEAR_HOST = RegularExpression.sequence(
    RegularExpression.either(
        PASSWORD_WITH_AT_SIGN_AND_SLASH,
        RegularExpression.sequence(
            PASSWORD_WITH_SLASH, UP_TO_LATER_AT_SIGN.one_or_more()
        ),
    ),
    ADDRESS_CHARACTER.zero_or_more(),
)
"""
All after the scheme of an address whose host may follow more than one ``@``.
"""

LONGEST_PASSWORD_LENGTH = 1024
"""
The most characters searched for the end of a password in an address without a scheme,
which keeps the time to read a long text without spaces short.
"""

PASSWORD_BEFORE_HOST = RegularExpression.sequence(
    CharacterSet.any_except("/:@(<,\"'`", Separator.WHITESPACE).repeated(
        minimum=1, maximum=LONGEST_PASSWORD_LENGTH
    ),
    RegularExpression.lookahead(
        piece=RegularExpression.sequence(
            "@",
            RegularExpression.negative_lookahead(
                piece=RegularExpression.sequence("sha", CharacterClass.DIGIT)
            ),
            NAME_CHARACTER.one_or_more(),
            ":",
            ADDRESS_CHARACTER,
        )
    ),
)
"""
A password of an address without a scheme; what a container image's digest follows is a
tag.
"""

PASSWORD_BEFORE_HOST_WITH_DOT = RegularExpression.sequence(
    RegularExpression.negative_lookahead(
        piece=RegularExpression.sequence(
            BEFORE_AT_SIGN_CHARACTER.repeated(
                minimum=0, maximum=LONGEST_PASSWORD_LENGTH
            ),
            "://",
        )
    ),
    CharacterSet.any_except("(<,\"'`", Separator.WHITESPACE).repeated(
        minimum=1, maximum=LONGEST_PASSWORD_LENGTH
    ),
    RegularExpression.lookahead(
        piece=RegularExpression.sequence("@", HOST_WITH_DOT, ":", ADDRESS_CHARACTER)
    ),
)
"""
A password of an address without a scheme, holding any character an address may.
"""

AT_SIGN_WITHIN_PASSWORD_LENGTH = RegularExpression.lookahead(
    piece=RegularExpression.sequence(
        CharacterSet.any_except("@").repeated(
            minimum=0, maximum=LONGEST_PASSWORD_LENGTH, keeping_all=True
        ),
        "@",
    )
)
"""
A position near enough to an ``@`` for a password of an address without a scheme, told by
reading what follows once.
"""

USER_BEFORE_HOST_AND_PATH = RegularExpression.sequence(
    RegularExpression.negative_lookbehind(
        piece=CharacterSet.any_except("=(<,\"'`", Separator.WHITESPACE)
    ),
    USER_AND_COLON,
    AT_SIGN_WITHIN_PASSWORD_LENGTH,
    RegularExpression.either(PASSWORD_BEFORE_HOST_WITH_DOT, PASSWORD_BEFORE_HOST),
)
"""
The user and password of an address without a scheme, as ``host:path`` is.
"""

PARAMETER_NAME_CHARACTER = CharacterSet.any_of(
    CharacterRange.ASCII_ALPHANUMERIC, "_.%-"
)
"""
A character of a URL parameter's name.
"""

LETTER = CharacterSet.any_of(CharacterRange.ASCII_LETTER)
"""
A letter, which joins a word to the one beside it.
"""

PARAMETER_VALUE_CHARACTER = CharacterSet.any_except('&#`"', Separator.WHITESPACE)
"""
A character of a URL parameter's value.
"""

CREDENTIAL_PARAMETER_NAME = RegularExpression.sequence(
    CharacterSet.any_of("?&"),
    RegularExpression.lookahead(
        piece=RegularExpression.sequence(
            PARAMETER_NAME_CHARACTER.case_insensitive().zero_or_more(),
            "=",
            PARAMETER_VALUE_CHARACTER,
        )
    ),
    PARAMETER_NAME_CHARACTER.zero_or_more(shortest=True),
    RegularExpression.either(
        RegularExpression.either(*CredentialParameterWord),
        RegularExpression.sequence(
            RegularExpression.negative_lookbehind(piece=LETTER),
            RegularExpression.either(*CredentialParameterWholeWord),
        ),
    ).case_insensitive(),
    CharacterSet.any_of("sS").optional(),
    RegularExpression.negative_lookahead(piece=LETTER),
    PARAMETER_NAME_CHARACTER.zero_or_more(),
    "=",
)
"""
The start of a URL parameter holding a credential, up to its value; that it has one is
told first, ignoring case as its words are told, so its name is not read again for every
word in it.
"""

CREDENTIAL_PARAMETER = RegularExpression.sequence(
    CREDENTIAL_PARAMETER_NAME.captured_as(group=CredentialParameterPart.NAME),
    PARAMETER_VALUE_CHARACTER.one_or_more(),
)
"""
A URL parameter holding a credential.
"""

CREDENTIAL_PATTERN = RegularExpression.either(
    RegularExpression.sequence(PASSWORD_WITH_SLASH, UP_TO_LATER_AT_SIGN.zero_or_more()),
    PASSWORD_WITH_AT_SIGN_AND_SLASH,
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
            place, so running it asks for the login of whoever runs it. An address
            whose host cannot be told for certain is left out.
        """
        command = ADDRESS_WITH_UNCLEAR_HOST.compiled().sub(self.replacement, command)
        return self.redacted(text=command).replace(f"{self.replacement}@", "")
