"""
Whether text read from a file names a repository git may be given.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

# %% the address


@dataclass(frozen=True, kw_only=True)
class RepositoryAddress:
    """
    What a file says a repository's address is.

    Mirrors ``names_a_repository_to_git`` and ``address_on_host`` in ``resolve-personal-
    notes-config.sh``.
    """

    text: str
    """
    The address as the file holds it.
    """

    @property
    def names_a_repository_to_git(self) -> bool:
        """
        :return: Whether git takes it as a remote's name, a path or a URL, rather than as
            an option or as a helper program to run.
        """
        if not self.text or self.text.startswith("-"):
            return False
        if any(unicodedata.category(character) == "Cc" for character in self.text):
            return False
        helper, separator, _ = self.text.partition("::")
        return not separator or not all(
            character.isascii() and (character.isalnum() or character in "+.-")
            for character in helper
        )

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
