"""
Tests for the workflows that run the Linux suites: that they run as parallel shards which
together hold every test, that one job reports whether every shard passed, and that the
downloads a shard needs come from caches no stale entry can answer.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import pytest
import yaml
from basstler import affected_tests
from basstler.affected_tests import Resolution, UnreadFile
from basstler.bash import Bash
from basstler.environment import GitHubActionsVariable
from basstler.git.commit import GitCommit
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github import earlier_tests
from basstler.github.earlier_tests import EarlierTestsOutput, ShardedRun
from basstler.github.environment import GitHubActionsOutputVariable
from basstler.github.locations import SuiteWorkflowLocation
from basstler.github.repository import Repository
from basstler.github.workflows import ActivityType, Job, TriggerEvent, Workflow
from basstler.github.workflows import WorkflowKey as GitHubWorkflowKey
from basstler.text_file import TextFile

from basstler_testing import suite_shard
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.workflow_definition import (
    Workflow as ParsedWorkflow,
)
from basstler_testing.workflow_definition import (
    ExpressionDelimiter,
    WorkflowJob,
    WorkflowKey,
    WorkflowStep,
)

# %% vocabulary


class JobKey(StrEnum):
    """
    The jobs of the tests workflow these tests read, by key.
    """

    USAGE = "usage"
    """
    Measures the Actions budget and looks for a changed requirement before any shard.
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

DRAFT_PASSED_JOB_NAME = "Draft tests passed"
"""
The name that job goes by on a draft, which may leave the lowest versions out.
"""

TESTS = Workflow.at(path=RepositoryLocation.TESTS_WORKFLOW.value)
"""
The workflow running the lint and the suites.
"""

LINUX_TESTS = ParsedWorkflow.read(path=RepositoryLocation.LINUX_TESTS_WORKFLOW.value)
"""
The workflow running one Python's shards, with the steps of its job.
"""

PARSED_TESTS = ParsedWorkflow.read(path=RepositoryLocation.TESTS_WORKFLOW.value)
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

DRAFT_CONDITION = "github.event.pull_request.draft"
"""
The condition that holds for a run of a draft pull request.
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
        f"{SymbolicReference.HEAD}^1",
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


# %% as many shards as the chosen suites need


ONE_SHARD_INPUT = "one-shard"
"""
The input through which a caller has one shard run every chosen suite.
"""

ONE_SHARD_OUTPUT = "one_shard"
"""
The output saying whether one shard is enough for the suites a pull request runs.
"""

SHARD_AXIS = "shard"
"""
The axis of a matrix numbering its shards.
"""


@dataclass(frozen=True, kw_only=True)
class ShardedCall:
    """
    A workflow running the suites as shards for a pull request, and what calls it.
    """

    caller: RepositoryLocation
    """
    The workflow of the pull request.
    """

    called: RepositoryLocation
    """
    The workflow holding the shards' matrix.
    """

    choosing_job: str
    """
    The job of :attr:`caller` saying whether one shard is enough.
    """


SHARDED_CALLS = [
    ShardedCall(
        caller=RepositoryLocation.TESTS_WORKFLOW,
        called=RepositoryLocation.LINUX_TESTS_WORKFLOW,
        choosing_job=JobKey.USAGE,
    ),
    ShardedCall(
        caller=RepositoryLocation.WINDOWS_PULL_REQUEST_TESTS_WORKFLOW,
        called=RepositoryLocation.WINDOWS_TESTS_WORKFLOW,
        choosing_job="select",
    ),
]
"""
The Linux shards and the Windows ones, each with the pull request's workflow.
"""


@pytest.mark.parametrize("call", SHARDED_CALLS, ids=lambda call: call.called.name)
def test_one_shard_leaves_out_every_shard_but_the_first(call: ShardedCall):
    """
    The matrix lists every shard, and excludes each but the first only when the caller
    asks for one; no shard is numbered ``-1``.
    """
    (job,) = yaml.safe_load(TextFile(path=call.called.value).read())[
        WorkflowKey.JOBS
    ].values()
    matrix = job[WorkflowKey.STRATEGY][WorkflowKey.MATRIX]

    assert matrix[GitHubWorkflowKey.EXCLUDE] == [
        {SHARD_AXIS: f"${{{{ inputs.{ONE_SHARD_INPUT} && {shard} || -1 }}}}"}
        for shard in matrix[SHARD_AXIS][1:]
    ]


@pytest.mark.parametrize("call", SHARDED_CALLS, ids=lambda call: call.called.name)
def test_only_an_answer_that_one_shard_is_enough_runs_one(call: ShardedCall):
    """
    A step that failed or did not run writes nothing, which runs every shard.
    """
    jobs = ParsedWorkflow.read(path=call.caller.value).jobs
    answer = jobs[call.choosing_job].output(output_name=ONE_SHARD_OUTPUT)

    assert (
        jobs[JobKey.SHARD].inputs[ONE_SHARD_INPUT]
        == f"${{{{ {answer.expression} == 'true' }}}}"
    )


@pytest.mark.parametrize("call", SHARDED_CALLS, ids=lambda call: call.called.name)
def test_the_shards_are_counted_for_the_suites_they_choose(call: ShardedCall):
    """
    The step deciding on one shard is given the options every shard chooses its suites
    with, under the condition the shards are given them.
    """
    jobs = ParsedWorkflow.read(path=call.caller.value).jobs
    choosing = jobs[call.choosing_job]
    step = choosing.step_identified_as(
        identifier=choosing.outputs[ONE_SHARD_OUTPUT].step_identifier
    )
    selection = jobs[JobKey.SHARD].inputs[SELECTION_INPUT]
    (words,) = (part for part in selection.split("'") if part.startswith("--"))

    assert (
        f"python -m {affected_tests.__name__} fits-one-shard {words}" in step.command,
        FULL_TESTS_CONDITION in step.condition,
    ) == (True, True)


# %% the versions a draft runs


RUN_SHARDS_INPUT = "run-shards"
"""
The input through which the tests workflow leaves a Python's shards out.
"""

REQUIREMENTS_CHANGED_OUTPUT = "requirements_changed"
"""
The output saying whether a pull request changes what the suites install.
"""


def alternatives(expression: str) -> list[str]:
    """
    :return: The operands ``||`` joins in *expression*, each on one line.
    """
    inner = expression.removeprefix(ExpressionDelimiter.OPENING).removesuffix(
        ExpressionDelimiter.CLOSING
    )
    return [" ".join(operand.split()) for operand in inner.split("||")]


def usage_output(output: str) -> str:
    """
    :return: The expression a later job reads *output* of the usage job with.
    """
    return parsed_job_of(JobKey.USAGE).output(output_name=output).expression


def test_only_a_draft_that_changes_no_requirement_leaves_the_lowest_versions_out():
    """
    Any one of these runs a Python's shards, so a push, a pull request ready for review
    and a requirement that could not be compared all run both, but for a Python an
    earlier run is named for.
    """
    requirements_changed = parsed_job_of(JobKey.USAGE).output(
        output_name=REQUIREMENTS_CHANGED_OUTPUT
    )
    expression = " ".join(parsed_job_of(JobKey.SHARD).inputs[RUN_SHARDS_INPUT].split())
    left_out, _, needed = expression.partition(" && (matrix")

    assert left_out == (
        f"{ExpressionDelimiter.OPENING} !({usage_output(EarlierTestsOutput.RUN)} != ''"
        f" && contains({usage_output(EarlierTestsOutput.RESOLUTIONS)},"
        " matrix.resolution))"
    )
    assert alternatives(
        f"matrix{needed}".removesuffix(f") {ExpressionDelimiter.CLOSING}")
    ) == [
        f"matrix.resolution == '{Resolution.LOCKED.name.lower()}'",
        f"!{DRAFT_CONDITION}",
        FULL_TESTS_CONDITION.removeprefix("!"),
        f"{requirements_changed.expression} != 'false'",
    ]


def test_the_shards_run_only_when_the_tests_workflow_asks_for_them():
    """
    The matrix of Pythons cannot leave one out by itself.
    """
    assert LINUX_TESTS.jobs[JobKey.SHARD].condition == f"inputs.{RUN_SHARDS_INPUT}"


def test_marking_a_draft_ready_runs_the_tests():
    """
    Its last draft run may have left the lowest versions out.
    """
    assert TESTS.trigger(event=TriggerEvent.PULL_REQUEST).activity_types == {
        *ActivityType.pull_request_defaults,
        ActivityType.READY_FOR_REVIEW,
    }


@pytest.mark.parametrize(
    ("changed_file", "output"),
    [
        ("README.md", "changed=false\n"),
        ("uv.lock", ""),
        ("pyproject.toml", ""),
        ("packages/hub/pyproject.toml", ""),
    ],
)
def test_a_changed_requirement_is_found_in_the_merge_of_the_pull_request(
    scratch_repository: ScratchRepository,
    tmp_path: Path,
    changed_file: str,
    output: str,
):
    """
    GitHub checks out the merge with the base, whose first parent is the base.
    """
    scratch_repository.run_git(
        GitSubcommand.COMMIT, GitOption.ALLOW_EMPTY, GitOption.MESSAGE, "the base"
    )
    scratch_repository.write(relative_path=changed_file, content="changed\n")
    scratch_repository.commit_everything(message="the pull request")

    assert requirement_step_output(scratch_repository, tmp_path) == output


def test_a_base_that_cannot_be_read_counts_as_a_changed_requirement(
    scratch_repository: ScratchRepository, tmp_path: Path
):
    """
    Without an answer both versions run.
    """
    scratch_repository.run_git(
        GitSubcommand.COMMIT,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "no base before it",
    )

    assert requirement_step_output(scratch_repository, tmp_path) == ""


def requirement_step_output(repository: ScratchRepository, directory: Path) -> str:
    """
    Run the step looking for a changed requirement as GitHub does.

    :param repository: What is checked out.
    :param directory: Where the step's output file is made.
    :return: What the step wrote into that file.
    """
    usage = parsed_job_of(JobKey.USAGE)
    step = usage.step_identified_as(
        identifier=usage.outputs[REQUIREMENTS_CHANGED_OUTPUT].step_identifier
    )
    written = TextFile(path=directory / "step-output.txt")
    written.write(text="")
    subprocess.run(
        Bash.locate(environment=os.environ).command("-e", "-c", step.command),
        cwd=repository.project_root,
        env={
            **os.environ,
            GitHubActionsOutputVariable.OUTPUT: written.path.as_posix(),
        },
        check=True,
    )
    return written.read()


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
        alternatives(declared_job(JobKey.PASSED)["name"])[-1],
        job_of(JobKey.PASSED).needs,
    ) == (f"'{PASSED_JOB_NAME}'", (JobKey.USAGE, JobKey.SHARD))


def test_a_draft_reports_under_another_name():
    """
    A pass that may have left the lowest versions out never reads as the whole one.
    """
    assert alternatives(declared_job(JobKey.PASSED)["name"]) == [
        f"{DRAFT_CONDITION} && {FULL_TESTS_CONDITION} && '{DRAFT_PASSED_JOB_NAME}'",
        f"'{PASSED_JOB_NAME}'",
    ]


def test_the_job_reports_even_when_a_shard_did_not_pass():
    """
    A skipped job reads as a pass for a job that needs it, unless the job runs anyway
    and looks at the result.
    """
    assert "always()" in job_of(JobKey.PASSED).condition


@pytest.mark.parametrize(
    ("shards_result", "earlier_run", "fails"),
    [
        ("success", "", False),
        ("failure", "", True),
        ("cancelled", "", True),
        ("skipped", "", True),
        ("", "", True),
        ("success", "41", False),
        ("failure", "41", True),
        ("cancelled", "41", True),
        ("skipped", "41", False),
        ("", "41", True),
    ],
)
def test_the_job_fails_unless_the_shards_succeeded(
    tmp_path: Path, shards_result: str, earlier_run: str, fails: bool
):
    """
    A shard that failed, was cancelled or was skipped never reads as a pass; only with
    an earlier run named may every shard be left out, which the last step then checks.
    """
    step = parsed_job_of(JobKey.PASSED).steps[0]
    summary = tmp_path / "summary.md"

    ended = subprocess.run(
        Bash.locate(environment=os.environ).command("-e", "-c", step.command),
        env={
            **os.environ,
            "SHARDS_RESULT": shards_result,
            "EARLIER_RUN": earlier_run,
            GitHubActionsVariable.STEP_SUMMARY: summary.as_posix(),
        },
        check=False,
    )

    assert (step.condition, step.environment, ended.returncode) == (
        None,
        {
            "SHARDS_RESULT": "${{ needs.test.result }}",
            "EARLIER_RUN": f"${{{{ {usage_output(EarlierTestsOutput.RUN)} }}}}",
        },
        int(fails),
    )


# %% what an earlier run already passed


EARLIER_TESTS_COMMAND = f"python -m {earlier_tests.__name__}"
"""
The command recording what a run tests and reading what an earlier one passed.
"""


def step_running(job: JobKey, *, command: str) -> WorkflowStep:
    """
    :param job: A job of the tests workflow.
    :param command: The subcommand of :data:`EARLIER_TESTS_COMMAND`.
    :return: The job's step running it.
    """
    (step,) = (
        step
        for step in parsed_job_of(job).steps
        if step.command and f"{EARLIER_TESTS_COMMAND} {command}" in step.command
    )
    return step


def test_a_step_is_named_after_what_the_run_tests():
    """
    GitHub lists the names of a run's steps, which is where a later run reads it.
    """
    usage = parsed_job_of(JobKey.USAGE)
    tested = usage.outputs[EarlierTestsOutput.TESTED]
    names = [step.get("name") for step in declared_job(JobKey.USAGE)[WorkflowKey.STEPS]]

    assert (
        usage.step_identified_as(identifier=tested.step_identifier),
        f"${{{{ steps.{tested.step_identifier}.outputs.{tested.output_name} }}}}"
        in names,
    ) == (step_running(JobKey.USAGE, command="describe"), True)


def test_only_marking_a_draft_ready_looks_for_an_earlier_run():
    """
    Any other event, and the label asking for every suite, leaves nothing out.
    """
    step = step_running(JobKey.USAGE, command="find")

    assert " ".join(step.condition.split()) == (
        f"github.event.action == '{ActivityType.READY_FOR_REVIEW}'"
        f" && {FULL_TESTS_CONDITION}"
    )


@pytest.mark.parametrize("command", ["describe", "find"])
def test_a_failure_to_read_an_earlier_run_does_not_stop_the_shards(command: str):
    """
    A step that fails writes no output, which runs every shard.
    """
    (declared,) = (
        step
        for step in declared_job(JobKey.USAGE)[WorkflowKey.STEPS]
        if f"{EARLIER_TESTS_COMMAND} {command}" in step.get("run", "")
    )

    assert (declared["continue-on-error"], declared["timeout-minutes"]) == (True, 1)


def test_the_job_checks_every_python_whenever_an_earlier_run_is_named():
    """
    The input leaving a Python out needs the same output, so none is left out unchecked.
    """
    named = f"{usage_output(EarlierTestsOutput.RUN)} != ''"
    steps = parsed_job_of(JobKey.PASSED).steps

    assert (
        steps[-1],
        [step.condition for step in steps[1:]],
        named in parsed_job_of(JobKey.SHARD).inputs[RUN_SHARDS_INPUT],
    ) == (step_running(JobKey.PASSED, command="confirm"), [named] * 4, True)


@pytest.mark.parametrize("identifier", [JobKey.USAGE, JobKey.PASSED])
def test_a_job_reading_an_earlier_run_only_reads(identifier: JobKey):
    """
    Listing runs and jobs takes no permission to write.
    """
    assert declared_job(identifier)["permissions"] == {
        "contents": "read",
        "actions": "read",
    }


@pytest.mark.parametrize("resolution", list(Resolution))
def test_a_shards_job_is_listed_under_the_name_an_earlier_run_is_read_by(
    resolution: Resolution,
):
    """
    A called workflow's job is listed after the job calling it.
    """
    (combination,) = (
        combination
        for combination in matrix_axes()["include"]
        if combination["resolution"] == resolution.command_line_name
    )
    called = yaml.safe_load(
        TextFile(path=RepositoryLocation.LINUX_TESTS_WORKFLOW.value).read()
    )[WorkflowKey.JOBS][JobKey.SHARD]
    listed = f"{declared_job(JobKey.SHARD)['name']} / {called['name']}"
    for axis, value in {**combination, SHARD_AXIS: 2}.items():
        listed = listed.replace(f"${{{{ matrix.{axis} }}}}", str(value))

    assert listed.endswith(
        ShardedRun.shard_job_name_ending(resolution=resolution, shard=2)
    )


@pytest.mark.parametrize(
    ("location", "read_by_the_command"),
    [
        (RepositoryLocation.TESTS_WORKFLOW, SuiteWorkflowLocation.TESTS),
        (RepositoryLocation.LINUX_TESTS_WORKFLOW, SuiteWorkflowLocation.LINUX_TESTS),
    ],
)
def test_an_earlier_run_is_read_from_the_workflows_that_run_the_tests(
    location: RepositoryLocation, read_by_the_command: SuiteWorkflowLocation
):
    """
    A renamed workflow would leave every earlier run unread.
    """
    assert RepositoryLocation.ROOT.value / read_by_the_command == location.value


# %% the steps run as GitHub runs them


HEAD_COMMIT = "the-change"
"""
The branch holding a scratch pull request's head commit.
"""

BASE_COMMIT = "the-base"
"""
The branch holding the commit a scratch pull request is merged onto.
"""


def evaluate(expression: str, *, values: Mapping[str, str]) -> str:
    """
    :param expression: An expression of ``==``, ``&&`` and ``||`` over outputs and
        quoted texts.
    :param values: The value of each output and context it may read.
    :return: What GitHub evaluates it to.
    """
    for alternative in expression.split(" || "):
        *conditions, result = alternative.split(" && ")
        compared = [condition.split(" == ") for condition in conditions]
        if all(
            evaluate(left, values=values) == evaluate(right, values=values)
            for left, right in compared
        ):
            return result[1:-1] if result.startswith("'") else values[result]
    raise AssertionError(expression)


def render(text: str, *, values: Mapping[str, str]) -> str:
    """
    :return: *text* with each expression in it replaced by its value.
    """
    first, *rest = text.split(ExpressionDelimiter.OPENING)
    for part in rest:
        expression, _, following = part.partition(ExpressionDelimiter.CLOSING)
        first += evaluate(" ".join(expression.split()), values=values) + following
    return first


@dataclass(frozen=True, kw_only=True)
class StepRun:
    """
    How a step ended whose ``python`` only records what it is called with.
    """

    exit_code: int
    """
    The step's own exit code.
    """

    function: Callable[..., None]
    """
    The command of :mod:`basstler.github.earlier_tests` it called.
    """

    arguments: Mapping[str, Any]
    """
    What it called the command with.
    """


def run_recording_step(
    step: WorkflowStep,
    *,
    values: Mapping[str, str],
    directory: Path,
    python_exit_code: int = 0,
    checkout: Path | None = None,
) -> StepRun:
    """
    :param step: A step calling a command of :mod:`basstler.github.earlier_tests`.
    :param values: The value of each output and context the step reads.
    :param directory: Where the stand-in for ``python`` is made.
    :param python_exit_code: What the stand-in ends with.
    :param checkout: What the step runs in.
    :return: How the step ended.
    """
    recorded = TextFile(path=directory / "recorded.txt")
    python = TextFile(path=directory / "python")
    python.write(
        text=TextFile(path=DatasetLocation.RECORDING_PYTHON.value)
        .read()
        .replace("RECORDED", recorded.path.as_posix())
        .replace("EXIT_CODE", str(python_exit_code))
    )
    python.path.chmod(0o755)
    ended = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-e", "-c", render(step.command, values=values)
        ),
        cwd=checkout or directory,
        env={
            **os.environ,
            "PATH": os.pathsep.join((str(directory), os.environ["PATH"])),
            **{
                name: render(value, values=values)
                for name, value in step.environment.items()
            },
        },
        check=False,
    )
    module_option, module, *words = recorded.read().splitlines()
    assert (module_option, module) == ("-m", earlier_tests.__name__)
    function, bound, _ = earlier_tests.app.parse_args(words)
    return StepRun(
        exit_code=ended.returncode, function=function, arguments=bound.arguments
    )


SHARD_ANSWERS = [("true", True), ("false", False), ("", False)]
"""
Each answer to whether one shard is enough, with what a command is told.
"""


@pytest.mark.parametrize(("answer", "one_shard"), SHARD_ANSWERS)
def test_a_run_is_described_by_its_head_and_the_base_it_is_merged_onto(
    scratch_repository: ScratchRepository, tmp_path: Path, answer: str, one_shard: bool
):
    """
    The base is what was merged, even after the branch it is on moved, or a run after
    main moved would read as testing the same.
    """
    scratch_repository.run_git(
        GitSubcommand.COMMIT,
        GitOption.ALLOW_EMPTY,
        GitOption.MESSAGE,
        "the first commit",
    )
    scratch_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.MOVE_AND_CHECK_OUT, "main"
    )
    scratch_repository.run_git(
        GitSubcommand.CHECKOUT, GitOption.NEW_BRANCH, HEAD_COMMIT
    )
    scratch_repository.run_git(
        GitSubcommand.COMMIT, GitOption.ALLOW_EMPTY, GitOption.MESSAGE, "the change"
    )
    scratch_repository.run_git(GitSubcommand.CHECKOUT, "main")
    scratch_repository.run_git(
        GitSubcommand.COMMIT, GitOption.ALLOW_EMPTY, GitOption.MESSAGE, "the base"
    )
    scratch_repository.run_git(GitSubcommand.BRANCH, BASE_COMMIT)
    scratch_repository.run_git(GitSubcommand.CHECKOUT, GitOption.DETACH)
    scratch_repository.run_git(
        GitSubcommand.MERGE, GitOption.NO_FAST_FORWARD, GitOption.NO_EDIT, HEAD_COMMIT
    )
    merge = commit_of(scratch_repository, SymbolicReference.HEAD).object_hash
    scratch_repository.run_git(GitSubcommand.CHECKOUT, "main")
    scratch_repository.run_git(
        GitSubcommand.COMMIT, GitOption.ALLOW_EMPTY, GitOption.MESSAGE, "main moved"
    )
    scratch_repository.run_git(GitSubcommand.CHECKOUT, GitOption.DETACH, merge)

    described = run_recording_step(
        step_running(JobKey.USAGE, command="describe"),
        values={"steps.shards.outputs.one_shard": answer},
        directory=tmp_path,
        checkout=scratch_repository.project_root,
    )

    assert described == StepRun(
        exit_code=0,
        function=earlier_tests.describe,
        arguments={
            "head": commit_of(scratch_repository, HEAD_COMMIT),
            "base": commit_of(scratch_repository, BASE_COMMIT),
            "one_shard": one_shard,
        },
    )


def commit_of(repository: ScratchRepository, revision: str) -> GitCommit:
    """
    :return: The commit *revision* names in *repository*.
    """
    return GitCommit(
        object_hash=repository.run_git(
            GitSubcommand.REVISION_PARSE, revision
        ).stdout.strip()
    )


def test_only_a_run_choosing_its_suites_is_described():
    """
    A run of every suite says nothing about the suites a later run chooses.
    """
    step = step_running(JobKey.USAGE, command="describe")

    assert " ".join(step.condition.split()) == (
        f"{PULL_REQUEST_CONDITION} && {FULL_TESTS_CONDITION}"
    )


THIS_RUN = {"github.repository": "owner/name", "github.run_id": "50"}
"""
What a step reads of the run it is part of.
"""


@pytest.mark.parametrize(("answer", "one_shard"), SHARD_ANSWERS)
def test_an_earlier_run_is_looked_for_with_what_this_run_tests(
    tmp_path: Path, answer: str, one_shard: bool
):
    """
    The head commit is the pull request's, never the merge that is checked out.
    """
    found = run_recording_step(
        step_running(JobKey.USAGE, command="find"),
        values={
            **THIS_RUN,
            "github.token": "token",
            "github.event.pull_request.head.sha": "a1",
            "steps.describe.outputs.tested": "Tests a1 on b2",
            "steps.shards.outputs.one_shard": answer,
        },
        directory=tmp_path,
    )

    assert found == StepRun(
        exit_code=0,
        function=earlier_tests.find,
        arguments={
            "repository": Repository(owner="owner", name="name"),
            "run": 50,
            "commit": GitCommit(object_hash="a1"),
            "tested": "Tests a1 on b2",
            "one_shard": one_shard,
        },
    )


@pytest.mark.parametrize(("answer", "one_shard"), SHARD_ANSWERS)
@pytest.mark.parametrize("exit_code", [0, 1])
def test_the_check_reads_the_named_run_and_ends_as_the_command_does(
    tmp_path: Path, exit_code: int, answer: str, one_shard: bool
):
    """
    A command that fails fails the step.
    """
    confirmed = run_recording_step(
        step_running(JobKey.PASSED, command="confirm"),
        values={
            **THIS_RUN,
            "github.token": "token",
            usage_output(EarlierTestsOutput.RUN): "40",
            usage_output(EarlierTestsOutput.TESTED): "Tests a1 on b2",
            usage_output(ONE_SHARD_OUTPUT): answer,
        },
        directory=tmp_path,
        python_exit_code=exit_code,
    )

    assert confirmed == StepRun(
        exit_code=exit_code,
        function=earlier_tests.confirm,
        arguments={
            "repository": Repository(owner="owner", name="name"),
            "run": 50,
            "earlier_run": 40,
            "tested": "Tests a1 on b2",
            "one_shard": one_shard,
        },
    )


def test_no_failure_of_the_job_that_reports_is_ignored():
    """
    A step or a job that continues on an error reads as a pass.
    """
    job = declared_job(JobKey.PASSED)

    assert [
        part for part in (job, *job[WorkflowKey.STEPS]) if "continue-on-error" in part
    ] == []


# %% everything runs on main


def test_a_push_to_main_runs_the_shards_whatever_the_files_changed():
    """
    The release waits for a run of everything, so no filter narrows a push.
    """
    push = TESTS.trigger(event=TriggerEvent.PUSH)

    assert (push.branches, push.paths) == (frozenset({"main"}), frozenset())
