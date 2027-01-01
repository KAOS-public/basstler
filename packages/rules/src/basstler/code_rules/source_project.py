"""
The project a source file belongs to, and whether that project depends on basstler.
"""

from __future__ import annotations

import codecs
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from basstler.code_rules.package_boundaries import InstalledLibraries
from basstler.json_model import RawValueReader, ValidatedJSONModel
from basstler.locations import WorkspaceLocation
from basstler.package_map import REQUIREMENT_NAME, Distribution, Workspace
from basstler.text_file import UTF_8, TextFile

BYTE_ORDER_MARK = codecs.BOM_UTF8.decode(UTF_8)
"""
What some editors write before a UTF-8 file's text.
"""

REQUIREMENT_MARKER_SEPARATOR = ";"
"""
What stands between a requirement and the condition it holds under.
"""

# %% the metadata


@dataclass(frozen=True, kw_only=True)
class OtherKindsAsAbsent(RawValueReader):
    """
    Reads a value that is not of the kind its key calls for as if the key were absent.
    """

    kind: type
    """
    The kind the key calls for.
    """

    absent: Any
    """
    What stands for a key that is absent.
    """

    def read(self, *, value: Any) -> Any:
        return value if isinstance(value, self.kind) else self.absent


StatedText = Annotated[str, OtherKindsAsAbsent(kind=str, absent="")]
"""
A text a project states; empty where it states anything else.
"""


class StatedDistribution(ValidatedJSONModel):
    """
    A ``[project]`` table as any project may write it, complete or not.
    """

    name: StatedText = ""
    """
    The name of the distribution the project builds; empty where the table has none.
    """

    dependencies: Annotated[
        tuple[StatedText, ...], OtherKindsAsAbsent(kind=list, absent=())
    ] = ()
    """
    The requirement specifiers the table states itself.
    """

    @property
    def certain_distribution_names(self) -> frozenset[str]:
        """
        The canonical names of the distributions installed wherever the project's code
        runs, as far as the table tells: its own, and each it requires without a
        condition.
        """
        matches = (
            REQUIREMENT_NAME.match(text.strip())
            for text in (self.name, *self.dependencies)
            if REQUIREMENT_MARKER_SEPARATOR not in text
        )
        return frozenset(
            InstalledLibraries.canonical_distribution_name(name=match.group())
            for match in matches
            if match
        )


class ProjectMetadata(ValidatedJSONModel):
    """
    What a project's ``pyproject.toml`` states about the distribution it builds.
    """

    project: Annotated[
        StatedDistribution, OtherKindsAsAbsent(kind=dict, absent=StatedDistribution())
    ] = StatedDistribution()
    """
    Its ``[project]`` table; empty where it builds no distribution or states it
    elsewhere.
    """


# %% the project


@dataclass(frozen=True, kw_only=True)
class SourceProject:
    """
    A directory holding a ``pyproject.toml``, and the source files below it.
    """

    directory: Path
    """
    The directory.
    """

    @classmethod
    def from_source_file(cls, *, path: Path) -> SourceProject | None:
        """
        :param path: A source file.
        :return: The innermost project holding the file; none where there is none.
        """
        return next(
            (
                cls(directory=directory)
                for directory in path.resolve().parents
                if (directory / WorkspaceLocation.METADATA).is_file()
            ),
            None,
        )

    @property
    def tables(self) -> dict[str, Any]:
        """
        The tables of the project's ``pyproject.toml``, by name.
        """
        text = TextFile(path=self.directory / WorkspaceLocation.METADATA).read()
        return tomllib.loads(text.removeprefix(BYTE_ORDER_MARK))

    @property
    def metadata(self) -> ProjectMetadata:
        """
        What the project's ``pyproject.toml`` states.
        """
        return ProjectMetadata.from_json(data=self.tables)

    @property
    def depends_on_basstler(self) -> bool:
        """
        Whether basstler is installed wherever the project's code runs: the project
        requires one of its distributions, is one, or is the workspace of them all.

        :attr:`Distribution.BUILD` is none of them, as it alone brings no other.
        """
        if any(
            directory.is_dir()
            for directory in Workspace(
                root=self.directory
            ).namespace_package.directories
        ):
            return True
        return not self.metadata.project.certain_distribution_names.isdisjoint(
            frozenset(Distribution) - {Distribution.BUILD}
        )
