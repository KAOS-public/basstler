"""
What an item-bootstrap operation answers with.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from basstler.exit_status import CommandReport
from basstler.json_model import ValidatedJSONModel
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode

# %% reports


class HasPlanAndItem(ValidatedJSONModel):
    """
    A report about one item of one plan.
    """

    plan_identifier: Annotated[str, Field(alias="plan")]
    """
    The plan the operation acted on.
    """

    item_identifier: Annotated[str, Field(alias="item")]
    """
    The item the operation acted on.
    """


class BootstrapReport(CommandReport, HasPlanAndItem):
    """
    What an operation on one item did, in the shape a caller acts on.
    """

    created_item: bool = False
    """
    Whether the item's manifest entry was written for the first time.
    """

    branch: str | None = None
    """
    The branch opened, when one was.
    """

    pull_request_number: int | None = None
    """
    The pull request opened, when one was.
    """

    pull_request_url: str | None = None
    """
    Where the opened pull request lives.
    """

    note_paragraphs: int | None = None
    """
    How many paragraphs the written note reads as, when one was written.
    """

    @property
    def exit_code(self) -> PlanItemBootstrapExitCode:
        return PlanItemBootstrapExitCode.SUCCESS

    def to_json(self) -> dict[str, Any]:
        """
        :return: The report, without what the operation did not do; a pull request whose
            address is unknown is reported with a null one.
        """
        done = {
            key: value for key, value in super().to_json().items() if value is not None
        }
        if self.pull_request_number is None:
            return done
        return {**done, "pull_request_url": self.pull_request_url}
