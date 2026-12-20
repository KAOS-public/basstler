"""
Tests for the workflow that runs the Linux suites: that they run as parallel shards which
together hold every test, that the suites a shard fails are named in the run's summary,
that one job reports whether every shard passed, and that the downloads a shard needs
come from caches no stale entry can answer.
"""

from __future__ import annotations

from enum import StrEnum

import pytest
import yaml
from basstler.github.workflows import Job, TriggerEvent, Workflow

from basstler_testing import suite_shard
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.workflow_definition import (
    Workflow as ParsedWorkflow,
)
from basstler_testing.workflow_definition import WorkflowJob, WorkflowKey

# %% vocabulary


class JobKey(StrEnum):
    """
    The jobs of the tests workflow these tests read, by key.
    """

    SHARD = "test"
    """
    Runs one shard of the suites on one Python.
    """

    PASSED = "passed"
    """
    Fails unless every shard passed.
    """


class ShellVariable(StrEnum):
    """
    The variables the shard job's script reads.
    """

    SHARD_COUNT = "SHARD_COUNT"
    """
    How many shards each Python's suites are split into.
    """

    STEP_SUMMARY = "GITHUB_STEP_SUMMARY"
    """
    The file a step appends the run's summary to.
    """


CACHE_ACTION = "actions/cache"
"""
The action that restores and saves a cache.
"""


class CacheInput(StrEnum):
    """
    The inputs of the cache action these tests read.
    """

    PATH = "path"
    KEY = "key"
    RESTORE_KEYS = "restore-keys"


class CachedDownload(StrEnum):
    """
    A download a shard caches, as its cache path writes it.
    """

    UV_PACKAGES = "~/.cache/uv"
    PLAYWRIGHT_BROWSERS = "~/.cache/ms-playwright"


PASSED_JOB_NAME = "Tests passed"
"""
The name of the one job a branch protection can require.
"""

TESTS = Workflow.at(RepositoryLocation.TESTS_WORKFLOW.value)
"""
The workflow running the lint and the suites.
"""

TEST_SUPPORT_DIRECTORY = "test_support"
"""
The directory holding the tests of the shared test helpers.
"""

PARSED_TESTS = ParsedWorkflow.read(RepositoryLocation.TESTS_WORKFLOW.value)
"""
The same workflow, with the steps and environments of its jobs.
"""


def job_of(identifier: JobKey) -> Job:
    """
    :return: The job of the tests workflow under *identifier*.
    """
    (job,) = (job for job in TESTS.jobs if job.identifier == identifier)
    return job


def parsed_job_of(identifier: JobKey) -> WorkflowJob:
    """
    :return: The same job, parsed for its steps and environment.
    """
    return PARSED_TESTS.jobs[identifier]


def shard_script() -> str:
    """
    :return: The shell the shard job runs the suites with.
    """
    (command,) = (
        step.command
        for step in parsed_job_of(JobKey.SHARD).steps
        if step.command and "pytest" in step.command
    )
    return command


def shard_count() -> int:
    """
    :return: How many shards the job's script splits each Python's suites into.
    """
    return int(parsed_job_of(JobKey.SHARD).environment[ShellVariable.SHARD_COUNT])


def declared_job(identifier: JobKey) -> dict:
    """
    :return: The job under *identifier* as the workflow file writes it.
    """
    workflow = yaml.safe_load(
        RepositoryLocation.TESTS_WORKFLOW.value.read_text(encoding="utf-8")
    )
    return workflow[WorkflowKey.JOBS][identifier]


def matrix_axes() -> dict[str, list]:
    """
    :return: The shard job's matrix, each axis by name with its values.
    """
    return declared_job(JobKey.SHARD)[WorkflowKey.STRATEGY][WorkflowKey.MATRIX]


# %% the shards


def test_the_shards_are_numbered_from_zero_up_to_their_count():
    """
    Every shard of the plugin's count has a job, so no test is left to a shard that
    never runs.
    """
    assert matrix_axes()["shard"] == list(range(shard_count()))


def test_every_python_the_shards_run_on_names_how_it_installs():
    """
    The shards of each Python install at the versions that Python's combination names.
    """
    assert matrix_axes()["python-version"] == [
        combination["python-version"] for combination in matrix_axes()["include"]
    ]


@pytest.mark.parametrize(
    "fragment",
    [
        f"-p {suite_shard.__name__}",
        f'{suite_shard.SuiteShardOption.INDEX} "${{{{ matrix.shard }}}}"',
        f'{suite_shard.SuiteShardOption.COUNT} "${{{ShellVariable.SHARD_COUNT}}}"',
    ],
)
def test_each_suite_runs_only_its_shard(fragment):
    """
    The plugin the Windows shards use leaves out every test another shard holds.
    """
    assert fragment in shard_script()


def test_a_shard_holding_none_of_a_suites_tests_does_not_fail():
    """
    Pytest exits with this status when the shard's share of a suite is empty.
    """
    exit_code = pytest.ExitCode.NO_TESTS_COLLECTED

    assert f"-ne {exit_code.value}" in shard_script()


def test_the_suites_a_shard_failed_are_named_in_the_summary():
    """
    A reader finds which distribution failed without opening the shard's log.
    """
    assert f'>> "${{{ShellVariable.STEP_SUMMARY}}}"' in shard_script()


def test_the_first_shard_runs_the_tests_of_test_support():
    """
    The tests of ``test_support`` belong to no distribution, so one shard runs them.
    """
    script = shard_script()

    assert f"pytest {TEST_SUPPORT_DIRECTORY}" in script
    assert 'matrix.shard }}" = "0"' in script


# %% the caches


def cache_step_for(download: CachedDownload) -> tuple[int, dict[str, str]]:
    """
    :param download: A download a shard caches.
    :return: The position in the shard job of the step that caches it, and its inputs.
    """
    (cache_step,) = (
        (position, step.inputs)
        for position, step in enumerate(parsed_job_of(JobKey.SHARD).steps)
        if step.action == CACHE_ACTION and step.inputs[CacheInput.PATH] == download
    )
    return cache_step


def position_of_suite_step() -> int:
    """
    :return: The position in the shard job of the step that runs the suites.
    """
    (position,) = (
        position
        for position, step in enumerate(parsed_job_of(JobKey.SHARD).steps)
        if step.command and "pytest" in step.command
    )
    return position


@pytest.mark.parametrize("download", list(CachedDownload))
def test_each_cached_download_is_restored_before_the_suites_run(download):
    """
    The step that installs the download finds the cache already in place.
    """
    position, _ = cache_step_for(download)

    assert position < position_of_suite_step()


@pytest.mark.parametrize("download", list(CachedDownload))
def test_a_cache_key_names_the_lock_and_the_requirements_it_was_resolved_from(download):
    """
    A change to the lock, or to a requirement the lowest versions are resolved from,
    names another cache.
    """
    _, inputs = cache_step_for(download)

    assert "hashFiles('uv.lock', 'packages/*/pyproject.toml')" in inputs[CacheInput.KEY]


@pytest.mark.parametrize("download", list(CachedDownload))
def test_a_cache_key_names_how_the_shard_installs(download):
    """
    The oldest Python at the lowest versions installs another Playwright than the lock
    names, so the two never share a cache.
    """
    _, inputs = cache_step_for(download)

    assert (
        "matrix.python-version" in inputs[CacheInput.KEY],
        "matrix.sync-options" in inputs[CacheInput.KEY],
    ) == (True, True)


@pytest.mark.parametrize("download", list(CachedDownload))
def test_a_cache_answers_only_to_its_exact_key(download):
    """
    A fallback key would restore the cache of another lock.
    """
    _, inputs = cache_step_for(download)

    assert CacheInput.RESTORE_KEYS not in inputs


# %% the job that reports


def test_one_job_reports_whether_every_shard_passed():
    """
    A branch protection requires this job, whatever the number of shards.
    """
    assert (
        declared_job(JobKey.PASSED)["name"],
        job_of(JobKey.PASSED).needs,
    ) == (PASSED_JOB_NAME, (JobKey.SHARD,))


def test_the_job_reports_even_when_a_shard_did_not_pass():
    """
    A skipped job reads as a pass for a job that needs it, unless the job runs anyway
    and looks at the result.
    """
    assert "always()" in job_of(JobKey.PASSED).condition


def test_the_job_fails_unless_the_shards_succeeded():
    """
    A shard that failed, was cancelled or was skipped never reads as a pass.
    """
    (step,) = parsed_job_of(JobKey.PASSED).steps

    assert (
        step.environment,
        '[ "${SHARDS_RESULT}" != "success" ]' in step.command,
        "exit 1" in step.command,
    ) == ({"SHARDS_RESULT": "${{ needs.test.result }}"}, True, True)


# %% everything runs on main


def test_a_push_to_main_runs_the_shards_whatever_the_files_changed():
    """
    The release waits for a run of everything, so no filter narrows a push.
    """
    push = TESTS.trigger(TriggerEvent.PUSH)

    assert (push.branches, push.paths) == (frozenset({"main"}), frozenset())
