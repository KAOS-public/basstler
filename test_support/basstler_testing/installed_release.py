"""
Telling a test's interpreters which release of a distribution they run, which a source
checkout has none of.
"""

from __future__ import annotations

from enum import StrEnum
from importlib import metadata
from pathlib import Path

from basstler.github.release_version import ReleaseVersion
from basstler.package_map import Distribution
from basstler.text_file import TextFile


class InstalledMetadataFile(StrEnum):
    """
    The files of an installed distribution's metadata directory that are read here.
    """

    METADATA = "METADATA"
    """
    Its name and version.
    """

    ENTRY_POINTS = "entry_points.txt"
    """
    What it contributes to other distributions.
    """


def write_installed_release(
    import_directory: Path, distribution: Distribution, release: ReleaseVersion
) -> None:
    """
    Write the metadata of an installed release, without the package itself.

    :param import_directory: A directory interpreters look for packages in, ahead of the
        one the distribution is installed in, whose entry points are kept.
    :param distribution: The distribution.
    :param release: The release its metadata names.
    """
    # A distribution's directory spells its name with underscores.
    directory = import_directory / (
        f"{distribution.replace('-', '_')}-{release}.dist-info"
    )
    directory.mkdir(parents=True)
    TextFile(path=directory / InstalledMetadataFile.METADATA).write(
        text=f"Metadata-Version: 2.1\nName: {distribution}\nVersion: {release}\n"
    )
    TextFile(path=directory / InstalledMetadataFile.ENTRY_POINTS).write(
        text="".join(
            f"[{entry_point.group}]\n{entry_point.name} = {entry_point.value}\n"
            for entry_point in metadata.distribution(distribution).entry_points
        )
    )
