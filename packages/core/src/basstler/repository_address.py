"""
Whether text a pointer holds names a repository the notes may be kept in.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from enum import StrEnum

# %% the address


class NetworkScheme(StrEnum):
    """
    The schemes of the URLs git reads from another computer.
    """

    HTTPS = "https"
    """
    HTTP over an encrypted connection.
    """

    HTTP = "http"
    """
    HTTP without encryption.
    """

    SSH = "ssh"
    """
    A secure shell.
    """

    GIT = "git"
    """
    Git's own protocol.
    """


@dataclass(frozen=True, kw_only=True)
class RepositoryAddress:
    """
    What a file says a repository's address is.

    Mirrors ``can_be_pointed_to`` and ``address_on_host`` in ``resolve-personal-notes-
    config.sh``.
    """

    text: str
    """
    The address as the file holds it.
    """

    def can_be_pointed_to(self, *, configured_url: str | None) -> bool:
        """
        :param configured_url: The URL of the clone's remote of this name, ``None`` for
            no such remote.
        :return: Whether a pointer holding it is followed: only to a remote of the clone
            or to a repository another computer serves.
        """
        if self.text.startswith("-") or any(
            unicodedata.category(character) == "Cc" for character in self.text
        ):
            return False
        if configured_url:
            return True
        scheme, separator, _ = self.text.partition("://")
        if separator:
            return scheme in set(NetworkScheme) and bool(self.on_host)
        return "::" not in self.text and bool(self.on_host)

    @property
    def on_host(self) -> str:
        """
        :return: The host and the whole path there, in lower case and without the user,
            port and suffix its forms differ in; empty for a path or a remote's name.
        """
        _, scheme_separator, after_scheme = self.text.partition("://")
        if scheme_separator:
            authority, _, path = after_scheme.partition("/")
        else:
            authority, _, path = self.text.partition(":")
        host = authority.rpartition("@")[2].partition(":")[0]
        path = path.strip("/").removesuffix(".git")
        # One letter before a colon is a Windows drive, and "/" stands only in a path.
        if "/" in authority or len(host) < 2 or not path:
            return ""
        return f"{host}/{path}".lower()

    def names_the_same_repository_as(self, *, other: RepositoryAddress) -> bool:
        """
        :param other: Another address.
        :return: Whether both are addresses of one repository on one host, whatever form
            each takes.
        """
        return bool(self.on_host) and self.on_host == other.on_host
