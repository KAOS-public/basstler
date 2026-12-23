"""
A ``pyproject.toml``'s ``[project]`` table, read or written by a test, and the build
backend's version source, read by one.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from basstler.locations import PackageLocation
from basstler.setup.dependencies import DeclaredRequirements
from basstler.text_file import TextFile


class HatchVersionKey(StrEnum):
    """
    The path through ``pyproject.toml`` to the build's version source, and that source's
    keys.
    """

    TOOL = "tool"
    """
    The table every tool's settings sit under.
    """

    HATCH = "hatch"
    """
    The build backend's own table.
    """

    VERSION = "version"
    """
    The table telling the backend where the version comes from.
    """

    SOURCE = "source"
    """
    The version source plugin the backend reads the version through.
    """

    FALLBACK_VERSION = "fallback-version"
    """
    The version a source with no git history builds as.
    """

    @classmethod
    def version_table(cls, *, pyproject: dict[str, Any]) -> dict[str, str]:
        """
        :param pyproject: A parsed ``pyproject.toml``.
        :return: Its ``[tool.hatch.version]`` table.
        """
        return pyproject[cls.TOOL][cls.HATCH][cls.VERSION]


@dataclass(frozen=True, kw_only=True)
class ProjectDeclaration:
    """
    The parts of a ``[project]`` table the suites read or write.
    """

    name: str
    """
    The distribution name.
    """

    dependencies: tuple[str, ...] = ()
    """
    The requirement specifiers, in the order the table states them.
    """

    requires_python: str | None = None
    """
    The interpreters the project supports, when the table states them.
    """

    dynamic: tuple[str, ...] = ()
    """
    The keys left for the build backend to resolve.
    """

    @classmethod
    def read(cls, *, path: Path) -> ProjectDeclaration:
        """
        :param path: A ``pyproject.toml``.
        :return: Its ``[project]`` table.
        """
        document = tomllib.loads(TextFile(path=path).read())
        stated = DeclaredRequirements.from_document(document=document)
        table = document["project"]
        return cls(
            name=stated.distribution_name,
            dependencies=stated.dependencies,
            requires_python=table.get("requires-python"),
            dynamic=tuple(table.get("dynamic", ())),
        )

    @classmethod
    def from_this_package(cls) -> ProjectDeclaration:
        """
        :return: The package's own ``[project]`` table, read straight from its source.
        """
        return cls.read(path=PackageLocation.META_PACKAGE_METADATA.value)

    def to_toml(self) -> str:
        """
        :return: A ``pyproject.toml`` holding this table's name, dependencies and
            interpreter requirement.
        """
        # A JSON string or list of strings is also a TOML one.
        lines = [
            "[project]",
            f"name = {json.dumps(self.name)}",
            f"dependencies = {json.dumps(list(self.dependencies))}",
        ]
        if self.requires_python is not None:
            lines.append(f"requires-python = {json.dumps(self.requires_python)}")
        return "\n".join(lines) + "\n"


@dataclass(frozen=True, kw_only=True)
class HatchVersionSource:
    """
    Where a ``pyproject.toml`` tells hatchling to read the version from.
    """

    source: str
    """
    The version source plugin, e.g. ``vcs`` for the latest git tag.
    """

    fallback_version: str | None
    """
    The version a source with no git history builds as, if one is set.
    """

    @classmethod
    def read(cls, *, path: Path) -> HatchVersionSource:
        """
        :param path: A ``pyproject.toml``.
        :return: Its ``[tool.hatch.version]`` table.
        """
        table = HatchVersionKey.version_table(
            pyproject=tomllib.loads(path.read_text(encoding="utf-8"))
        )
        return cls(
            source=table[HatchVersionKey.SOURCE],
            fallback_version=table.get(HatchVersionKey.FALLBACK_VERSION),
        )

    @classmethod
    def from_this_package(cls) -> HatchVersionSource:
        """
        :return: The package's own version source, read straight from its source.
        """
        return cls.read(path=PackageLocation.META_PACKAGE_METADATA.value)
