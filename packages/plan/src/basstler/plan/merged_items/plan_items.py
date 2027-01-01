"""
The items of one plan whose pull requests GitHub reports merged, recorded done in its
manifest so a save drops them as landed.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from basstler.exit_codes import CommandFailure, ExitCode, ManifestToolsExitCode
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import PullRequestReference
from basstler.plan.manifest_change import ManifestChange
from basstler.plan.model import ItemStatus, PlanItem, PlanManifest
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% merged items


@dataclass(frozen=True, kw_only=True)
class MergedItems:
    """
    The items of one plan whose pull requests GitHub reports merged, though the plan
    does not record them done.
    """

    manifest: PlanManifest
    """
    The plan whose items are looked up.
    """

    pull_request_source: PullRequestSource
    """
    Where the items' pull requests are read from.
    """

    @property
    def pending_references(self) -> dict[str, PullRequestReference]:
        """
        :return: The pull request of each item not yet done that has one, by the item's
            identifier, in manifest order.
        """
        return {
            item.identifier: PullRequestReference(
                repository=self.manifest.repository_of(item=item),
                number=item.pull_request_number,
            )
            for item in self.manifest.items
            if item.status is not ItemStatus.DONE
            and item.pull_request_number is not None
        }

    @cached_property
    def items(self) -> list[PlanItem]:
        """
        :return: The merged items, in manifest order.
        :raises CommandFailure: If a pull request could not be read.
        """
        references = self.pending_references
        merged = []
        for item in self.manifest.items:
            if item.identifier not in references:
                continue
            record = self.pull_request_source.pull_request(
                reference=references[item.identifier]
            )
            if record is not None and record.was_merged:
                merged.append(item)
        return merged

    @property
    def recorded_manifest(self) -> PlanManifest:
        """
        :return: The manifest with every merged item's status set to done.
        """
        return self.manifest.mark_items_done(
            identifiers={item.identifier for item in self.items}
        )

    @classmethod
    def record(
        cls, *, manifest_path: Path, pull_request_source: PullRequestSource
    ) -> ExitCode:
        """
        Set the status of every merged item of the manifest at *manifest_path* to done,
        printing one line per item; a read that fails is printed and changes nothing.

        :param manifest_path: The ``plan.yaml`` to record the merged items in.
        :param pull_request_source: Where the items' pull requests are read from.
        :return: :attr:`ManifestToolsExitCode.SUCCESS`, or the status of the failed
            read.
        """
        written_text = TextFile(path=manifest_path).read()
        merged_items = cls(
            manifest=PlanManifest.from_yaml(text=written_text, path=manifest_path),
            pull_request_source=pull_request_source,
        )
        try:
            items = merged_items.items
        except CommandFailure as failure:
            logger.error(f"Could not read which items' pull requests merged: {failure}")
            return failure.exit_code
        if not items:
            return ManifestToolsExitCode.SUCCESS
        ManifestChange(
            written_text=written_text, changed_manifest=merged_items.recorded_manifest
        ).write(path=manifest_path)
        for item in items:
            logger.info(
                f"{item.identifier}: pull request #{item.pull_request_number} merged, "
                f"recorded done"
            )
        return ManifestToolsExitCode.SUCCESS
