"""
Whether a manifest's parts are shaped so the rules and the site build can read them.
"""

from __future__ import annotations

from collections.abc import Sized
from dataclasses import dataclass
from typing import Any

from basstler.plan.exceptions import (
    MissingManifestKey,
    UnreadableValue,
    ValidationProblem,
)
from basstler.plan.model import ManifestKey


@dataclass(frozen=True, kw_only=True)
class ManifestShape:
    """
    The keys a manifest must hold and the lists of mappings it declares.
    """

    manifest: dict[str, Any]
    """
    The plan.yaml content, as ``yaml.safe_load`` returned it.
    """

    @property
    def problems(self) -> list[ValidationProblem]:
        """
        Every part that cannot be read, empty when all can.
        """
        identifier, name = ManifestKey.IDENTIFIER, ManifestKey.NAME
        return [
            *self.missing_keys(
                mapping=self.manifest,
                required=(identifier, ManifestKey.TITLE, ManifestKey.DESCRIPTION),
                listed=None,
            ),
            *self.list_problems(
                listed=ManifestKey.ITEMS, required=(ManifestKey.TITLE,)
            ),
            *self.list_problems(listed=ManifestKey.TRACKS, required=(identifier, name)),
            *self.list_problems(listed=ManifestKey.WAVES, required=(identifier, name)),
        ]

    def missing_keys(
        self,
        *,
        mapping: dict[str, Any],
        required: tuple[ManifestKey, ...],
        listed: ManifestKey | None,
    ) -> list[ValidationProblem]:
        """
        :param listed: The key of the list holding the mapping, ``None`` for the plan.
        :return: A problem for each required key the mapping lacks.
        """
        return [
            MissingManifestKey(
                plan_identifier=self.manifest.get(ManifestKey.IDENTIFIER.key),
                key=key,
                listed=listed,
            )
            for key in required
            if key.key not in mapping
        ]

    def list_problems(
        self, *, listed: ManifestKey, required: tuple[ManifestKey, ...]
    ) -> list[ValidationProblem]:
        """
        :param listed: A key of the plan holding a list of mappings, or nothing.
        :param required: The keys each of the mappings must hold.
        """
        written = self.manifest.get(listed.key, [])
        # The items may be left empty in any way, the others only as a collection.
        if not written and (listed is ManifestKey.ITEMS or isinstance(written, Sized)):
            return []
        if not isinstance(written, list):
            return [self.unreadable(key=listed, written=written, listed=None)]
        return [
            problem
            for entry in written
            for problem in self.entry_problems(
                entry=entry, listed=listed, required=required
            )
        ]

    def entry_problems(
        self, *, entry: Any, listed: ManifestKey, required: tuple[ManifestKey, ...]
    ) -> list[ValidationProblem]:
        """
        :return: The problems of one entry of the list under *listed*.
        """
        if not isinstance(entry, dict):
            return [self.unreadable(key=listed, written=entry, listed=None)]
        missing = self.missing_keys(mapping=entry, required=required, listed=listed)
        # An item's id and track have rules of their own.
        if listed is ManifestKey.ITEMS:
            return missing
        return missing + [
            self.unreadable(key=key, written=entry[key.key], listed=listed)
            for key in (ManifestKey.IDENTIFIER, ManifestKey.WAVE)
            if isinstance(entry.get(key.key), (list, dict, set))
        ]

    def unreadable(
        self, *, key: ManifestKey, written: Any, listed: ManifestKey | None
    ) -> UnreadableValue:
        """
        :return: The problem of a value of a kind nothing can read.
        """
        return UnreadableValue(
            plan_identifier=self.manifest.get(ManifestKey.IDENTIFIER.key),
            key=key,
            listed=listed,
            written=written,
        )
