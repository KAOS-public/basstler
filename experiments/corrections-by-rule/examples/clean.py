"""
Code that keeps the three rules, close to code that breaks them.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, kw_only=True)
class HasTag:
    """
    Declares the shared field once.
    """

    tag: str
    """
    The tag.
    """


@dataclass(frozen=True, kw_only=True)
class ReleasedVersion(HasTag):
    """
    Inherits the field.
    """

    def folder(self) -> str:
        """
        :return: The folder.
        """
        words = [word.strip().lower() for word in self.tag.split("-") if word.strip()]
        return "/".join(["releases", *words, "files"])


@dataclass(kw_only=True)
class ReleaseCollector:
    """
    Is mutable because collecting is what it is for.
    """

    found: list[ReleasedVersion] = field(default_factory=list)
    """
    The releases so far.
    """

    def collect(self, *, version: ReleasedVersion) -> None:
        """
        :param version: A release to keep.
        """
        self.found.append(version)
