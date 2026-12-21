"""
The errors reading a catalogue document can end in.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException


@dataclass
class UnsupportedCatalogueFormat(DataclassException, ValueError):
    """
    Raised when a document is no catalogue, or one of a format version this release does
    not read.
    """

    format_name: str
    """
    The format the document names.
    """

    format_version: int
    """
    The version it names.
    """

    supported_version: int
    """
    The version this release reads.
    """

    def error_message(self) -> str:
        return (
            f"cannot read format {self.format_name!r} version {self.format_version}: "
            f"this release reads version {self.supported_version} of the code catalogue"
        )

    def suggest_correction(self) -> str:
        return (
            "write the document again with this release, or read it with the release "
            "that wrote it"
        )
