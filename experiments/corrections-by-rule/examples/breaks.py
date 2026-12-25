"""
Code that breaks each of the three rules once.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(kw_only=True)
class ReleasedVersion:
    """
    Breaks rule 75: it is only read. Its field ``tag`` breaks rule 56.
    """

    tag: str
    """
    The tag.
    """

    def folder(self) -> str:
        """
        :return: The folder, by statements that break rule 29.
        """
        words = [word.strip().lower() for word in self.tag.split("-") if word.strip()]
        return "/".join(["releases", *words, "files"])


@dataclass(frozen=True, kw_only=True)
class WithdrawnVersion:
    """
    Declares the same field and the same statements again.
    """

    tag: str
    """
    The tag.
    """

    def withdrawn_folder(self) -> str:
        """
        :return: The folder.
        """
        words = [word.strip().lower() for word in self.tag.split("-") if word.strip()]
        return "/".join(["releases", *words, "files"])
