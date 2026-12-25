"""
The Actions budget basstler holds every workflow in ``.github/workflows`` to.

Edit this file by hand from here on.
"""

from __future__ import annotations

from basstler.github.actions_budget import ActionsBudget, WorkflowLimits

# %% the budget


def actions_budget() -> ActionsBudget:
    """
    :return: This repository's Actions budget.
    """
    return ActionsBudget(
        overrides={
            # The Windows shards it calls run only for a push to main, yet are counted
            # on every pull-request push.
            "tests.yml": WorkflowLimits(jobs_per_push_run=19),
            # The choice of distributions and the eight Windows shards it calls; a draft
            # runs none of them, and a change affecting no distribution only the first.
            "windows-pull-request-tests.yml": WorkflowLimits(jobs_per_push_run=9),
            # The four shards of the recording and the job joining their records; a
            # pull request runs it only when it changes the recording.
            "suite-reads.yml": WorkflowLimits(jobs_per_push_run=5),
        },
    )
