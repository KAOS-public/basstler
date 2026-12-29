"""
What git is told a commit by: the commit itself, or an expression git resolves to one.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.git_vocabulary.reference import SymbolicReference

# %% any revision


class Revision(Interface):
    """
    Anything naming one commit to git.
    """

    @abstractmethod
    def __str__(self) -> str:
        """
        :return: The text git is given for it.
        """


# %% a revision git has yet to resolve


@dataclass(frozen=True, kw_only=True)
class UnresolvedRevision(Revision):
    """
    A revision whose commit only git can tell, such as a branch or ``HEAD~2``.

    It may name no commit, and another one after a fetch.
    """

    expression: str
    """
    The revision as git's command line takes it.
    """

    def __str__(self) -> str:
        return self.expression

    @classproperty
    def head(cls) -> UnresolvedRevision:
        """
        What is checked out.
        """
        return cls(expression=SymbolicReference.HEAD)
