"""
Reading the code modification plans a commit records having applied.
"""

from __future__ import annotations

import pytest

from basstler.review_triage.exceptions import UnknownRecordedPlanError
from basstler.review_triage.recorded_plans import PlanRecord, RecordedPlan

# %% records named on the command line


def test_a_record_names_the_commit_and_the_plan_it_applied() -> None:
    """
    A record names the commit and the plan it applied.
    """
    argument = (
        f"abc123{PlanRecord.separator}{RecordedPlan.WORKSPACE_PACKAGES.recorded_name}"
    )
    assert PlanRecord.from_argument(argument=argument) == PlanRecord(
        commit="abc123", plan=RecordedPlan.WORKSPACE_PACKAGES
    )


def test_a_record_naming_an_unknown_plan_is_refused() -> None:
    """
    A record naming an unknown plan is refused.
    """
    with pytest.raises(UnknownRecordedPlanError):
        PlanRecord.from_argument(argument=f"abc123{PlanRecord.separator}unknown")
