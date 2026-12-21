"""
Tests for the workflow recording what each suite reads: that every push to main runs it,
with the suite command and the tracer installed, and that no release waits for it.
"""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest
import yaml
from basstler import affected_tests, suite_reads
from basstler.github.workflows import TriggerEvent, Workflow
from basstler.text_file import TextFile

from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.release_workflow import WorkflowFileKey, release_workflow_file
from basstler_testing.workflow_definition import Workflow as ParsedWorkflow

SUITE_READS = Workflow.at(path=RepositoryLocation.SUITE_READS_WORKFLOW.value)
"""
The workflow recording what each suite reads.
"""

(RECORD_JOB,) = ParsedWorkflow.read(
    path=RepositoryLocation.SUITE_READS_WORKFLOW.value
).jobs.values()
"""
Its one job, with its steps.
"""

TRACER = "strace"
"""
The system tool the job traces the suites with.
"""


def position_of_step_running(text: str) -> int:
    """
    :return: The position of the one step of the job whose shell holds *text*.
    """
    (position,) = (
        position
        for position, step in enumerate(RECORD_JOB.steps)
        if step.command and text in step.command
    )
    return position


# %% when it runs


def test_every_push_to_main_records_the_reads():
    """
    The record is of what was merged, whatever the files changed.
    """
    push = SUITE_READS.trigger(event=TriggerEvent.PUSH)

    assert (push.branches, push.paths) == (frozenset({"main"}), frozenset())


def test_no_release_waits_for_the_record():
    """
    The release follows the Tests workflow only, so a read reported never holds it.
    """
    followed = release_workflow_file()[True][TriggerEvent.WORKFLOW_RUN][
        WorkflowFileKey.WORKFLOWS
    ]
    name = yaml.safe_load(
        TextFile(path=RepositoryLocation.SUITE_READS_WORKFLOW).read()
    )[WorkflowFileKey.NAME]

    assert name not in followed


@pytest.mark.parametrize(
    "module", [affected_tests, suite_reads], ids=lambda module: module.__name__
)
def test_a_pull_request_changing_the_recording_runs_it(module):
    """
    A change to the code starting the tracer or reducing its trace runs it on real
    suites before it merges.
    """
    source = Path(module.__file__).relative_to(RepositoryLocation.ROOT.value)

    assert (
        source.as_posix() in SUITE_READS.trigger(event=TriggerEvent.PULL_REQUEST).paths
    )


# %% what it runs


def test_the_job_runs_every_suite_with_the_suite_command_recording_reads():
    """
    The suites run in their own environments, as the Linux shards run them.
    """
    command = RECORD_JOB.steps[
        position_of_step_running(affected_tests.__name__)
    ].command
    words = shlex.split(command)
    module_start = words.index(affected_tests.__name__) + 1

    function, bound, _ = affected_tests.app.parse_args(words[module_start:])

    assert (function, bound.arguments["record_reads"]) == (
        affected_tests.run_suites,
        True,
    )


def test_the_tracer_is_installed_before_the_suites_run():
    """
    The runner's image does not promise it.
    """
    assert position_of_step_running(f"install --yes --quiet {TRACER}") < (
        position_of_step_running(affected_tests.__name__)
    )
