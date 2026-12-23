"""
Checking what an item's manifest entry claims against local git.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_serializer

from basstler.exit_status import CommandReport
from basstler.json_model import RawValueReader, ValidatedJSONModel
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.item_bootstrap.report import HasPlanAndItem
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanItem,
)

# %% checking an item


class ManifestKeyByName(RawValueReader):
    """
    Reads a manifest key a report names by its text.
    """

    def read(self, *, value: str | ManifestKey) -> ManifestKey:
        if isinstance(value, ManifestKey):
            return value
        return next(
            manifest_key for manifest_key in ManifestKey if manifest_key.key == value
        )


class StalenessFinding(ValidatedJSONModel):
    """
    One recorded field that local git contradicts.
    """

    manifest_key: Annotated[ManifestKey, ManifestKeyByName(), Field(alias="field")]
    """
    The field whose recorded value is stale.
    """

    recorded: str | None
    """
    What the manifest says, or ``None`` where it says nothing.
    """

    observed: str
    """
    What git shows instead, in the terms a reader acts on.
    """

    @field_serializer("manifest_key")
    def manifest_key_text(self, manifest_key: ManifestKey) -> str:
        """
        :return: The field, by the key the manifest spells it with.
        """
        return manifest_key.key


class StalenessReport(CommandReport, HasPlanAndItem):
    """
    Which of an item's recorded fields local git contradicts, if any.
    """

    findings: tuple[StalenessFinding, ...]
    """
    Every stale field, in the order the fields are checked.
    """

    @property
    def exit_code(self) -> PlanItemBootstrapExitCode:
        if self.findings:
            return PlanItemBootstrapExitCode.MANIFEST_IS_STALE
        return PlanItemBootstrapExitCode.SUCCESS


@dataclass(frozen=True, kw_only=True)
class ItemCheckRequest:
    """
    Which item to compare against local git, and the remote its branch is published to.

    Local git only: the plan site compares the manifest against GitHub on every build,
    so what is left is the window before a push.
    """

    plan_identifier: str
    """
    The plan the item belongs to.
    """

    item_identifier: str
    """
    The item to check.
    """

    remote: str = "origin"
    """
    The remote the item's branch would be published to.
    """

    def check(self, *, project_root: Path) -> StalenessReport:
        """
        Compare the item's recorded fields against what local git shows.

        :param project_root: The repository to run within.
        :raises UnknownPlanError: If the plan has no manifest on the notes branch.
        :raises UnknownItemError: If the plan tracks no item of that id.
        :return: What is stale, if anything.
        """
        item = PlanItem(
            content=PlanDocuments.load(
                plan_identifier=self.plan_identifier, project_root=project_root
            ).item(item_identifier=self.item_identifier)
        )
        recorded_branch = item.branch
        if not recorded_branch:
            findings: tuple[StalenessFinding, ...] = ()
        elif not ProjectCheckout(project_root=project_root).branch_is_published(
            branch=recorded_branch, remote=self.remote
        ):
            findings = (
                StalenessFinding(
                    manifest_key=ManifestKey.BRANCH,
                    recorded=recorded_branch,
                    observed=f"no branch of that name on {self.remote}",
                ),
            )
        else:
            findings = self.fields_a_published_branch_requires(
                item=item, branch=recorded_branch
            )
        return StalenessReport(
            plan_identifier=self.plan_identifier,
            item_identifier=self.item_identifier,
            findings=findings,
        )

    @staticmethod
    def fields_a_published_branch_requires(
        *, item: PlanItem, branch: str
    ) -> tuple[StalenessFinding, ...]:
        """
        :param item: The item's parsed manifest mapping.
        :param branch: The published branch it records.
        :return: One finding per field an item whose branch is published still leaves
            unset or contradicts.
        """
        observed = f"{branch} is published"
        recorded_status = item.content.get(ManifestKey.STATUS.key)
        status_findings = (
            (
                StalenessFinding(
                    manifest_key=ManifestKey.STATUS,
                    recorded=recorded_status,
                    observed=observed,
                ),
            )
            if recorded_status is not None
            and ItemStatus(recorded_status) is ItemStatus.NOT_STARTED
            else ()
        )
        return status_findings + tuple(
            StalenessFinding(
                manifest_key=manifest_key, recorded=None, observed=observed
            )
            for manifest_key, recorded in (
                (ManifestKey.SESSION, item.session),
                (ManifestKey.PULL_REQUEST_NUMBER, item.pull_request_number),
            )
            if recorded is None
        )
