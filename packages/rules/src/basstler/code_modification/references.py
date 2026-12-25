"""
The matcher of a name that refers to a given object, however the file imports it.
"""

from __future__ import annotations

from dataclasses import dataclass

from libcst import matchers
from libcst.metadata import (
    QualifiedName,
    QualifiedNameProvider,
    QualifiedNameSource,
)

# %% the reference


@dataclass(frozen=True, kw_only=True)
class ReferenceTo:
    """
    A name or attribute that refers to a module, or to something in it, through the
    imports of the file it is in.
    """

    qualified_name: str
    """
    The dotted name of the module, function or class referred to, as ``shutil.rmtree``.
    """

    @property
    def matcher(self) -> matchers.MatchMetadataIfTrue:
        """
        The matcher a name or attribute satisfies when it refers to
        :attr:`qualified_name` or to a member of it; a pattern using it is found with
        the metadata of its module.
        """
        return matchers.MatchMetadataIfTrue(
            QualifiedNameProvider, lambda names: self.is_referred_to(names=names)
        )

    @property
    def exact_matcher(self) -> matchers.MatchMetadataIfTrue:
        """
        :attr:`matcher`, but of :attr:`qualified_name` alone and not of its members, as
        which a method called on what a function returns counts.
        """
        return matchers.MatchMetadataIfTrue(
            QualifiedNameProvider,
            lambda names: any(self.is_named_by(name=name) for name in names),
        )

    @property
    def sole_matcher(self) -> matchers.MatchMetadataIfTrue:
        """
        :attr:`exact_matcher`, but only where the name can refer to nothing else, as one
        imported in two ways does.
        """
        return matchers.MatchMetadataIfTrue(
            QualifiedNameProvider,
            lambda names: (
                bool(names) and all(self.is_named_by(name=name) for name in names)
            ),
        )

    def is_named_by(self, *, name: QualifiedName) -> bool:
        """
        :param name: A qualified name a node refers to.
        :return: Whether it is :attr:`qualified_name`, and not that of an object the
            file itself gives the name of the module.

        >>> open_function = ReferenceTo(qualified_name="io.open")
        >>> [
        ...     open_function.is_named_by(name=QualifiedName("io.open", source))
        ...     for source in (QualifiedNameSource.IMPORT, QualifiedNameSource.LOCAL)
        ... ]
        [True, False]
        """
        return (
            name.name == self.qualified_name
            and name.source is not QualifiedNameSource.LOCAL
        )

    def is_referred_to(self, *, names: set[QualifiedName]) -> bool:
        """
        :param names: The qualified names a node refers to.
        :return: Whether one of them is :attr:`qualified_name` or a member of it.
        """
        return any(
            name.name == self.qualified_name
            or name.name.startswith(f"{self.qualified_name}.")
            for name in names
        )
