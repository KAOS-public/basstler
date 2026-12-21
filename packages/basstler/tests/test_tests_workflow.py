"""
Tests for the workflows that run the Linux suites: that they run as parallel shards which
together hold every test, that one job reports whether every shard passed, and that the
downloads a shard needs come from caches no stale entry can answer.
"""

from __future__ import annotations

import shlex
from enum import StrEnum

import pytest
import yaml
from basstler import affected_tests
from basstler.affected_tests import UnreadFile
from basstler.github.workflows import Job, TriggerEvent, Workflow

from basstler_testing import suite_shard
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.shard_workflow import (
    ALWAYS,
    DURATIONS_RECORD,
    balancing_fragments,
    durations_upload,
)
from basstler_testing.workflow_definition import (
    Workflow as ParsedWorkflow,
)
from basstler_testing.workflow_definition import (
    ExpressionDelimiter,
    WorkflowJob,
    WorkflowKey,
)

# %% vocabulary


class JobKey(StrEnum):
    """
    The jobs of the tests workflow these tests read, by key.
    """

    SHARD = "test"
    """
    Runs the shards of the suites on one Python, in the tests workflow, and one shard in
    the Linux workflow it calls.
    """

    PASSED = "passed"
    """
    Fails unless every shard passed.
    """


class StrategyExpression(StrEnum):
    """
    The expressions a job reads its place among its matrix's jobs with.
    """

    INDEX = "${{ strategy.job-index }}"
    """
    The job's position, counting from zero.
    """

    TOTAL = "${{ strategy.job-total }}"
    """
    How many jobs the matrix has.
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

LINUX_TESTS = ParsedWorkflow.read(RepositoryLocation.LINUX_TESTS_WORKFLOW.value)
"""
The workflow running one Python's shards, with the steps of its job.
"""

PARSED_TESTS = ParsedWorkflow.read(RepositoryLocation.TESTS_WORKFLOW.value)
"""
The tests workflow, with the steps and environments of its jobs.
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
    :return: The shell one shard of the Linux workflow runs the suites with.
    """
    (command,) = (
        step.command
        for step in LINUX_TESTS.jobs[JobKey.SHARD].steps
        if step.command and affected_tests.__name__ in step.command
    )
    return command


def declared_job(identifier: JobKey) -> dict:
    """
    :return: The job under *identifier* as the tests workflow file writes it.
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


def test_each_python_runs_its_shards_in_the_linux_workflow():
    """
    The called workflow's matrix is the one place that says how many shards there are.
    """
    linux_tests = RepositoryLocation.LINUX_TESTS_WORKFLOW.value.relative_to(
        RepositoryLocation.ROOT.value
    )

    assert job_of(JobKey.SHARD).reusable_workflow == f"./{linux_tests.as_posix()}"


def test_every_python_the_shards_run_on_names_how_it_installs():
    """
    The shards of each Python install at the versions that Python's combination names.
    """
    assert matrix_axes()["python-version"] == [
        combination["python-version"] for combination in matrix_axes()["include"]
    ]


def test_a_shard_runs_every_suite_with_the_command_a_person_runs():
    """
    CI and a local run differ only in the arguments, so they run the same suites.
    """
    assert f"python -m {affected_tests.__name__} run" in shard_script()


@pytest.mark.parametrize(
    "fragment",
    [
        f"-p {suite_shard.__name__}",
        f'{suite_shard.SuiteShardOption.INDEX} "{StrategyExpression.INDEX}"',
        f'{suite_shard.SuiteShardOption.COUNT} "{StrategyExpression.TOTAL}"',
    ],
)
def test_each_suite_runs_only_the_share_of_its_shard_among_the_matrixs_jobs(fragment):
    """
    The shard's index and the count come from the matrix, so the two never disagree.
    """
    assert fragment in shard_script()


# %% the suites a pull request's changes choose


SELECTION_INPUT = "selection"
"""
The input through which the tests workflow tells each shard how to choose its suites.
"""

FULL_TESTS_LABEL = "full-tests"
"""
The label that makes a pull request run every suite.
"""

PULL_REQUEST_CONDITION = "github.event_name == 'pull_request'"
"""
The condition that holds for a run of a pull request.
"""

FULL_TESTS_CONDITION = (
    f"!contains(github.event.pull_request.labels.*.name, '{FULL_TESTS_LABEL}')"
)
"""
The condition that holds for a pull request without :data:`FULL_TESTS_LABEL`.
"""

NOTHING = "''"
"""
The empty text an expression falls back to, which leaves every suite to run.
"""


def selection_expression() -> str:
    """
    :return: The expression the tests workflow passes as :data:`SELECTION_INPUT`.
    """
    return declared_job(JobKey.SHARD)[WorkflowKey.INPUTS][SELECTION_INPUT]


def test_a_pull_request_without_the_full_tests_label_runs_the_suites_it_affects():
    """
    The changes since the base choose, and a file no suite reads runs none, as the user
    chose; anything else, a push to main above all, passes nothing and runs every suite.
    """
    expression = selection_expression()
    (words,) = (part for part in expression.split("'") if part.startswith("--"))

    function, bound, _ = affected_tests.app.parse_args(["run", *shlex.split(words)])

    assert (
        function,
        bound.arguments["changed_since"],
        bound.arguments["unread_file"],
        PULL_REQUEST_CONDITION in expression,
        FULL_TESTS_CONDITION in expression,
        expression.removesuffix(ExpressionDelimiter.CLOSING)
        .rstrip()
        .endswith(f"|| {NOTHING}"),
    ) == (
        affected_tests.run_suites,
        "HEAD^1",
        UnreadFile.RUNS_NO_SUITE,
        True,
        True,
        True,
    )


def test_a_shard_passes_the_choice_to_the_suite_command_before_pytests_arguments():
    """
    After ``--`` the words would reach pytest.
    """
    command = shard_script()

    assert command.index(f"${{{{ inputs.{SELECTION_INPUT} }}}}") < command.index(" -- ")


# %% the caches


def cache_step_for(download: CachedDownload) -> tuple[int, dict[str, str]]:
    """
    :param download: A download a shard caches.
    :return: The position in the shard job of the step that caches it, and its inputs.
    """
    (cache_step,) = (
        (position, step.inputs)
        for position, step in enumerate(LINUX_TESTS.jobs[JobKey.SHARD].steps)
        if step.action == CACHE_ACTION and step.inputs[CacheInput.PATH] == download
    )
    return cache_step


def position_of_suite_step() -> int:
    """
    :return: The position in the shard job of the step that runs the suites.
    """
    (position,) = (
        position
        for position, step in enumerate(LINUX_TESTS.jobs[JobKey.SHARD].steps)
        if step.command and affected_tests.__name__ in step.command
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
        "inputs.python-version" in inputs[CacheInput.KEY],
        "inputs.resolution" in inputs[CacheInput.KEY],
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


# %% shares balanced by the seconds each test took


@pytest.mark.parametrize(
    "fragment", balancing_fragments(RepositoryLocation.LINUX_TEST_DURATIONS)
)
def test_a_shard_balances_by_this_runners_durations_and_records_its_own(fragment):
    """
    Each test goes to the shard that so far takes the least time, by what it took on
    runners of this operating system.
    """
    assert fragment in shard_script()


def test_a_shard_keeps_the_durations_it_recorded_whether_its_tests_passed_or_not():
    upload = durations_upload(LINUX_TESTS.jobs[JobKey.SHARD])

    assert (upload.condition, upload.inputs["path"]) == (ALWAYS, DURATIONS_RECORD)
