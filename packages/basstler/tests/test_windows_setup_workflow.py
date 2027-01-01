"""
Tests for the workflow that runs the personal-notes setup on Windows: that it runs only
for pull requests, and not for the documents beside the hooks.
"""

from __future__ import annotations

from fnmatch import fnmatch

import pytest

from basstler.locations import PluginLocation
from basstler.github.workflows import Trigger, TriggerEvent, Workflow

from basstler_testing.constants.paths import RepositoryLocation

WINDOWS_SETUP = Workflow.at(path=RepositoryLocation.WINDOWS_SETUP_WORKFLOW.value)
"""
The workflow under test.
"""

# %% the changes it runs for


def only_trigger() -> Trigger:
    """
    :return: The one event the workflow answers to.
    """
    (trigger,) = WINDOWS_SETUP.triggers
    return trigger


def test_the_workflow_runs_only_for_pull_requests():
    """
    A push runs nothing on a Windows runner, so no change is paid for twice.
    """
    assert only_trigger().event is TriggerEvent.PULL_REQUEST


@pytest.mark.parametrize(
    ("hooks_file", "left_out"),
    [
        (PluginLocation.SESSION_RULES, True),
        (PluginLocation.SESSION_START_SCRIPT, False),
        (PluginLocation.HOOK_REGISTRATIONS, False),
    ],
)
def test_a_document_beside_the_hooks_is_left_out_and_what_the_hooks_run_is_not(
    hooks_file: PluginLocation, left_out: bool
):
    """
    Each file of the hooks' directory beside whether a filter starting with ``!`` leaves
    it out.
    """
    changed = (RepositoryLocation.PLUGIN.value / hooks_file).relative_to(
        RepositoryLocation.ROOT.value
    )

    assert (
        any(
            fnmatch(changed.as_posix(), pattern.removeprefix("!"))
            for pattern in only_trigger().paths
            if pattern.startswith("!")
        )
        == left_out
    )
