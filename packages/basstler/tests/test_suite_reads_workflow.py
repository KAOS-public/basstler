"""
Tests for the workflow recording what each suite reads: that every push to main runs it
as shards, with the suite command and the tracer installed, that one job joins the
shards' records, and that no release waits for it.
"""

from __future__ import annotations

import shlex
from enum import StrEnum
from pathlib import Path

import pytest
import yaml
from basstler import affected_tests, suite_reads
from basstler.github.workflows import Job, TriggerEvent, Workflow
from basstler.text_file import TextFile

from basstler_testing import suite_shard
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.release_workflow import WorkflowFileKey, release_workflow_file
from basstler_testing.workflow_definition import Workflow as ParsedWorkflow
from basstler_testing.workflow_definition import WorkflowJob

SUITE_READS = Workflow.at(path=RepositoryLocation.SUITE_READS_WORKFLOW.value)
"""
The workflow recording what each suite reads.
"""


class JobKey(StrEnum):
    """
    The jobs of the workflow, by key.
    """

    RECORD = "record"
    """
    Records what one shard of every suite reads.
    """

    JOIN = "join"
    """
    Reports what each suite read, joined over the shards.
    """


class StrategyExpression(StrEnum):
    """
    The expressions a shard reads its place among the matrix's jobs with.
    """

    INDEX = "${{ strategy.job-index }}"
    TOTAL = "${{ strategy.job-total }}"


class ArtifactAction(StrEnum):
    """
    The actions that hand the shards' records to the job joining them.
    """

    UPLOAD = "actions/upload-artifact"
    DOWNLOAD = "actions/download-artifact"


class ArtifactInput(StrEnum):
    """
    The inputs of the artifact actions these tests read.
    """

    NAME = "name"
    PATTERN = "pattern"
    PATH = "path"


PARSED_SUITE_READS = ParsedWorkflow.read(
    path=RepositoryLocation.SUITE_READS_WORKFLOW.value
)
"""
The workflow, with the steps of its jobs.
"""

RECORD_JOB = PARSED_SUITE_READS.jobs[JobKey.RECORD]
"""
The job each shard runs.
"""

JOIN_JOB = PARSED_SUITE_READS.jobs[JobKey.JOIN]
"""
The job joining the shards' records.
"""

TRACER = "strace"
"""
The system tool the job traces the suites with.
"""


def position_of_step_running(text: str) -> int:
    """
    :return: The position of the one step of the shard's job whose shell holds *text*.
    """
    (position,) = (
        position
        for position, step in enumerate(RECORD_JOB.steps)
        if step.command and text in step.command
    )
    return position


def parsed_command(job: WorkflowJob) -> tuple[object, dict]:
    """
    :return: The function the job's call of the suite command runs, and its arguments.
    """
    (command,) = (
        step.command
        for step in job.steps
        if step.command and affected_tests.__name__ in step.command
    )
    words = shlex.split(command)
    function, bound, _ = affected_tests.app.parse_args(
        words[words.index(affected_tests.__name__) + 1 :]
    )
    return function, bound.arguments


def job_of(identifier: JobKey) -> Job:
    """
    :return: The job under *identifier*, as the Actions budget reads it.
    """
    (job,) = (job for job in SUITE_READS.jobs if job.identifier == identifier)
    return job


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


def test_each_shard_runs_every_suite_with_the_suite_command_recording_reads():
    """
    The suites run in their own environments, as the Linux shards run them, and each
    record lands where the shard uploads its records from.
    """
    function, arguments = parsed_command(RECORD_JOB)
    upload = RECORD_JOB.step_using(action=ArtifactAction.UPLOAD)

    assert (function, arguments["record_reads"]) == (
        affected_tests.run_suites,
        Path(upload.inputs[ArtifactInput.PATH]),
    )


@pytest.mark.parametrize(
    "fragment",
    [
        f"-p {suite_shard.__name__}",
        f'{suite_shard.SuiteShardOption.INDEX} "{StrategyExpression.INDEX}"',
        f'{suite_shard.SuiteShardOption.COUNT} "{StrategyExpression.TOTAL}"',
    ],
)
def test_each_shard_runs_only_its_share_of_every_suite(fragment):
    """
    The shard's index and the count come from the matrix, so the two never disagree.
    """
    assert (
        fragment
        in RECORD_JOB.steps[position_of_step_running(affected_tests.__name__)].command
    )


def test_a_shard_uploads_its_records_even_when_a_suite_failed():
    """
    A failing test does not make what its suite read before it unknown; each shard's
    records are an artifact of its own.
    """
    upload = RECORD_JOB.step_using(action=ArtifactAction.UPLOAD)

    assert (
        upload.condition,
        StrategyExpression.INDEX in upload.inputs[ArtifactInput.NAME],
    ) == ("always()", True)


def test_the_join_reports_even_when_a_shard_did_not_pass():
    """
    A shard that timed out must show as lost reads, so the join runs after it, unless a
    newer run replaced this one.
    """
    join = job_of(JobKey.JOIN)

    assert (join.needs, "!cancelled()" in join.condition) == (
        (JobKey.RECORD,),
        True,
    )


def test_the_join_reads_the_records_of_as_many_shards_as_the_matrix_runs():
    """
    It downloads every shard's artifact and expects a record of each suite from each
    shard, so a missing one is lost, never nothing read.
    """
    download = JOIN_JOB.step_using(action=ArtifactAction.DOWNLOAD)
    upload_name = RECORD_JOB.step_using(action=ArtifactAction.UPLOAD).inputs[
        ArtifactInput.NAME
    ]
    function, arguments = parsed_command(JOIN_JOB)

    assert (
        function,
        arguments["directory"],
        arguments["shard_count"],
        upload_name.removesuffix(StrategyExpression.INDEX),
    ) == (
        affected_tests.join_reads,
        Path(download.inputs[ArtifactInput.PATH]),
        job_of(JobKey.RECORD).instances,
        download.inputs[ArtifactInput.PATTERN].removesuffix("*"),
    )


def test_the_tracer_is_installed_before_the_suites_run():
    """
    The runner's image does not promise it.
    """
    assert position_of_step_running(f"install --yes --quiet {TRACER}") < (
        position_of_step_running(affected_tests.__name__)
    )
