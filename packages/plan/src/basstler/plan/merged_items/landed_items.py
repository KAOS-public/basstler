"""
Dropping landed items from the plans of a notes branch.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from basstler.locations import ProjectLocation
from basstler.plan.manifest_change import ManifestChange
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.model import PlanDocument, PlanManifest
from basstler.plan.size_limits import PlanFiles
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class LandedItems:
    """
    Records items of a notes branch's plans done and saves the plans without them.
    """

    root: Path
    """
    The notes branch's working tree.
    """

    def drop(self, *, manifest_path: Path, identifiers: set[str]) -> str:
        """
        Record items of one plan done and save the plan without its landed items.

        :param manifest_path: The plan's manifest.
        :param identifiers: The items that landed.
        :return: The plan's id.
        """
        # Saving an earlier plan may have released dependencies of this one.
        written_text = TextFile(path=manifest_path).read()
        written = PlanManifest.from_yaml(text=written_text, path=manifest_path)
        ManifestChange(
            written_text=written_text,
            changed_manifest=written.mark_items_done(identifiers=identifiers),
        ).write(path=manifest_path)
        self.save_without_landed_items(plan_directory=manifest_path.parent)
        return written.identifier

    @staticmethod
    def save_without_landed_items(*, plan_directory: Path) -> None:
        """
        Save the plan in *plan_directory* again through :meth:`PlanFiles.stage`, which
        leaves out its landed items and removes the plan once none are left.

        :param plan_directory: The plan's own directory on the notes branch.
        """
        destination = PlanFiles(
            manifest=plan_directory / PlanDocument.MANIFEST,
            roadmap=plan_directory / PlanDocument.ROADMAP,
        )
        # stage reads its source while it writes its destination, so it saves a copy.
        with tempfile.TemporaryDirectory() as copy_directory:
            copy = PlanFiles(
                manifest=Path(copy_directory) / PlanDocument.MANIFEST,
                roadmap=Path(copy_directory) / PlanDocument.ROADMAP,
            )
            shutil.copyfile(destination.manifest, copy.manifest)
            TextFile(path=copy.roadmap).write(
                text=TextFile(path=destination.roadmap).read()
                if destination.roadmap.exists()
                else ""
            )
            copy.stage(destination=destination)

    def write_branch_index(self) -> None:
        """
        Write the index of the branches the plans' items are on anew.
        """
        index = self.root / ProjectLocation.PLAN_BRANCH_INDEX
        index.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=index).write(
            text=BranchIndex(
                scratch_directory=self.root,
                plans_directory=ProjectLocation.PLANS,
                manifest_filename=PlanDocument.MANIFEST,
            ).render()
        )
