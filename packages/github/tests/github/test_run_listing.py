"""
Tests for :meth:`basstler.github.run_listing.RunListing.deciding_run`: which run tells
whether a workflow works.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime

import pytest

from basstler.github.repository import Repository
from basstler.github.run_listing import ListedRun, RunListing
from basstler.github.states import CheckOutcome
from basstler.locations import WorkflowLocation
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

# %% recorded listings


@pytest.fixture
def recorded_listing() -> dict:
    """
    :return: GitHub's listing of a queued run, a cancelled one and a succeeded one.
    """
    return json.loads(
        TextFile(path=DatasetLocation.PLAN_SITE_DISPATCH_RUNS_REPLACED).read()
    )


@pytest.fixture
def replaced_runs(recorded_listing) -> list[ListedRun]:
    """
    :return: The runs of :func:`recorded_listing`.
    """
    return RunListing.from_json(data=recorded_listing).workflow_runs


def deciding_run_of(
    *runs: ListedRun, not_before: datetime | None = None
) -> ListedRun | None:
    """
    :param runs: One workflow's runs, newest first.
    :param not_before: When a run has to have started to tell while the latest goes on.
    :return: The run that tells whether it works.
    """
    return RunListing(workflow_runs=list(runs)).deciding_run(
        workflow=runs[0].workflow_file_path, not_before=not_before
    )


# %% while the latest run has not ended


@pytest.mark.parametrize(
    "status", ["queued", "in_progress", "requested", "waiting", "pending"]
)
def test_the_last_run_that_ended_decides_while_the_latest_goes_on(
    status, recorded_listing
):
    """
    In every status GitHub gives an unfinished run, the succeeded run decides.
    """
    recorded_listing["workflow_runs"][0]["status"] = status

    unfinished, _, succeeded = RunListing.from_json(data=recorded_listing).workflow_runs

    assert deciding_run_of(unfinished, succeeded) == succeeded


def test_a_run_going_on_after_a_cancelled_one_leaves_nothing_to_decide_by(
    replaced_runs,
):
    """
    A cancelled run may have run out of time, so the success before it does not decide.
    """
    assert deciding_run_of(*replaced_runs) is None


def test_a_run_from_before_a_change_does_not_decide_while_the_latest_goes_on(
    replaced_runs,
):
    """
    With what the workflow needs changed since the succeeded run, only the queued one
    can tell.
    """
    queued, cancelled, succeeded = replaced_runs

    assert deciding_run_of(queued, succeeded, not_before=cancelled.created_at) is None


# %% once the latest run has ended


@pytest.mark.parametrize(
    "outcome",
    [
        CheckOutcome.SUCCESS,
        CheckOutcome.FAILURE,
        CheckOutcome.CANCELLED,
        CheckOutcome.TIMED_OUT,
        CheckOutcome.ACTION_REQUIRED,
        CheckOutcome.NEUTRAL,
        CheckOutcome.SKIPPED,
        CheckOutcome.STALE,
        CheckOutcome.STARTUP_FAILURE,
    ],
)
def test_the_latest_run_decides_once_it_ended(outcome, replaced_runs):
    """
    However the latest run ended, it decides: a cancelled one no later run replaced ran
    out of time or was stopped by hand.
    """
    latest = replace(replaced_runs[0], outcome=outcome)

    assert deciding_run_of(latest, *replaced_runs[1:]) == latest


def test_the_latest_run_decides_once_it_ended_whatever_changed_since(replaced_runs):
    """
    With no newer run to wait for, an ended run decides though a change followed it.
    """
    queued, _, succeeded = replaced_runs

    assert deciding_run_of(succeeded, not_before=queued.created_at) == succeeded


# %% the query for scheduled runs


def test_the_latest_scheduled_run_is_asked_for_by_its_event():
    """
    Without the filter GitHub lists runs started by hand too, which say nothing about
    the schedule.
    """
    path = RunListing.latest_scheduled_run_path(
        repository=Repository.parse(text="an-owner/a-repository"),
        workflow=WorkflowLocation.PLAN_SITE,
    )

    assert path == (
        "repos/an-owner/a-repository/actions/workflows/plan-site.yml/runs"
        "?event=schedule&per_page=1"
    )
