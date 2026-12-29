"""
What the release workflow tags a merge commit as, and its tag step against a scratch remote.
"""

from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import pytest
import yaml

from basstler.environment import GitHubActionsVariable
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.release_version import (
    MalformedVersion,
    MergedPullRequest,
    PlannedRelease,
    PullRequestLabel,
    Release,
    ReleaseVersion,
    VersionPart,
)
from basstler.github.repository import Repository
from basstler.github.workflows import ActivityType, Trigger, TriggerEvent, WorkflowKey
from basstler.github.workflows import Workflow as DeclaredWorkflow
from basstler.locations import PathEnumeration, BasstlerRepositoryLocation
from basstler.github.environment import GitHubActionsOutputVariable
from basstler.github.locations import ReleaseRepositoryLocation
from basstler.text_file import TextFile

from basstler_testing.constants.environment import SearchPathVariable
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import (
    NEEDS_SCRIPT_AS_EXECUTABLE,
    ExecutableStubDirectory,
)
from basstler_testing.release_workflow import (
    ReleaseWorkflowVariable,
    plugin_release_branch,
    release_branch,
    WorkflowFileKey,
    release_workflow_file,
)
from basstler_testing.scratch_repository import (
    ScratchRepository,
    initialize_bare_repository,
)
from basstler_testing.script_runner import BashCommandRunner
from basstler_testing.workflow_definition import Workflow


class ReleaseSampleVersion(StrEnum):
    """
    The versions the release-version tests tag or expect.
    """

    RELEASED = "1.0.0"
    """
    The version the scratch checkout is tagged at.
    """

    NEXT_PATCH = "1.0.1"
    """
    :attr:`RELEASED` with its patch part bumped: what a merge releases unless labelled.
    """

    NEXT_MINOR = "1.1.0"
    """
    :attr:`RELEASED` with its minor part bumped.
    """

    NEXT_MAJOR = "2.0.0"
    """
    :attr:`RELEASED` with its major part bumped.
    """

    UNMERGED = "3.0.0"
    """
    A version tagged on a branch the checked-out commit does not contain.
    """

    FIRST = "0.1.0"
    """
    What a repository with no release yet releases.
    """


class ReleaseSampleTag(StrEnum):
    """
    Tags the release-version tests put on a scratch checkout that release nothing.
    """

    NOT_A_RELEASE = "nightly"
    """
    A tag that names no version.
    """

    MALFORMED = "v1.x"
    """
    A tag shaped like a release whose version is not one.
    """


class ReleaseSampleLabel(StrEnum):
    """
    A label that chooses no part.
    """

    UNRELATED = "bug"
    """
    A label every repository has, which releases a patch.
    """


class ReleaseStepCommand(StrEnum):
    """
    The commands that pick out one step of the release workflow each.
    """

    PUSH = "git push"
    """
    Only the tag step pushes.
    """

    READ_PULL_REQUESTS = "gh api"
    """
    Only the step reading the merged pull requests asks GitHub's REST interface.
    """


class ReleaseSampleFile(PathEnumeration):
    """
    The files of a scratch checkout the release-version tests change, relative to its
    root.
    """

    PACKAGE_MODULE = Path("src") / "sample" / "__init__.py"
    """
    A module of the scratch checkout's package.
    """

    SKILL = Path("plugin") / "skills" / "sample" / "SKILL.md"
    """
    A skill of the scratch checkout's plugin.
    """

    DOCUMENTATION = Path("docs") / "guide.md"
    """
    Documentation, which no install runs but which still makes a new release.
    """

    PLUGIN_MANIFEST = ReleaseRepositoryLocation.PLUGIN_MANIFEST.value
    """
    The scratch checkout's plugin manifest, a copy of this repository's.
    """


CHANGE = "changed = True\n"
"""
What a test writes to change a file.
"""


def version(sample: ReleaseSampleVersion) -> ReleaseVersion:
    """
    :param sample: A sample version.
    :return: It, parsed.
    """
    return ReleaseVersion.parse(text=sample)


def pull_request_json(number: int, *labels: str) -> dict[str, Any]:
    """
    :param number: The pull request's number.
    :param labels: The names of its labels.
    :return: The pull request as GitHub's ``commits/<sha>/pulls`` returns one.
    """
    return dataclasses.asdict(
        MergedPullRequest(number, tuple(PullRequestLabel(label) for label in labels))
    )


def merged(number: int, *labels: str) -> MergedPullRequest:
    """
    :param number: The pull request's number.
    :param labels: The names of its labels.
    :return: The pull request, parsed.
    """
    return MergedPullRequest.from_json(data=pull_request_json(number, *labels))


def change_and_commit(repository: ScratchRepository, path: Path) -> None:
    """
    :param repository: The scratch checkout.
    :param path: The file to change, relative to its root.
    """
    repository.write(relative_path=path, content=CHANGE)
    repository.commit_everything(message=f"Change {path}")


@pytest.fixture
def released_checkout(tmp_path) -> ScratchRepository:
    """
    :return: A scratch checkout with a package, a plugin and some documentation, tagged
        at :attr:`ReleaseSampleVersion.RELEASED`.
    """
    repository = ScratchRepository.create(parent_directory=tmp_path)
    for path in ReleaseSampleFile:
        repository.write(relative_path=path, content="")
    repository.write(
        relative_path=ReleaseSampleFile.PLUGIN_MANIFEST,
        content=RepositoryLocation.PLUGIN_MANIFEST.read_text(encoding="utf-8"),
    )
    repository.commit_everything(message="Release")
    repository.git.run(GitSubcommand.TAG, version(ReleaseSampleVersion.RELEASED).tag)
    return repository


def release_of(repository: ScratchRepository) -> Release:
    """
    :param repository: The scratch checkout.
    :return: Its release.
    """
    return Release(checkout=repository.project_root)


# %% the latest release


def test_the_latest_release_is_the_highest_tag_the_commit_contains(released_checkout):
    """
    Tags that name no version, and releases on a branch never merged, are not releases
    of this commit.
    """
    released_checkout.git.run(GitSubcommand.TAG, ReleaseSampleTag.NOT_A_RELEASE)
    released_checkout.git.run(GitSubcommand.TAG, ReleaseSampleTag.MALFORMED)
    released_checkout.git.run(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "side"
    )
    change_and_commit(released_checkout, ReleaseSampleFile.DOCUMENTATION)
    released_checkout.git.run(
        GitSubcommand.TAG, version(ReleaseSampleVersion.UNMERGED).tag
    )
    released_checkout.git.run(
        GitSubcommand.CHECKOUT, GitOption.QUIET, SymbolicReference.PREVIOUS_BRANCH
    )

    assert release_of(released_checkout).latest_release() == version(
        ReleaseSampleVersion.RELEASED
    )


def test_releases_are_read_though_git_lists_tags_in_columns(released_checkout):
    """
    Git then prints several tags on one line, also into a pipe.
    """
    latest = version(ReleaseSampleVersion.UNMERGED)
    released_checkout.git.run(GitSubcommand.TAG, latest.tag)
    released_checkout.git.run(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.COLUMNS, "always"
    )

    release = release_of(released_checkout)

    assert (release.latest_release(), release.is_released()) == (latest, True)


def test_there_is_no_latest_release_before_the_first(tmp_path):
    """There is no latest release before the first."""
    repository = ScratchRepository.create(parent_directory=tmp_path)
    repository.write(relative_path=ReleaseSampleFile.PACKAGE_MODULE, content="")
    repository.commit_everything(message="First")

    assert release_of(repository).latest_release() is None


def test_the_unreleased_commits_are_the_first_parent_line_since_the_latest_release(
    released_checkout,
):
    """
    A merge commit stands for its whole pull request, so the commits merged in are not
    listed: each listed commit is one GitHub associates a pull request with.
    """
    released_checkout.git.run(
        GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "feature"
    )
    change_and_commit(released_checkout, ReleaseSampleFile.SKILL)
    released_checkout.git.run(
        GitSubcommand.CHECKOUT, GitOption.QUIET, SymbolicReference.PREVIOUS_BRANCH
    )
    change_and_commit(released_checkout, ReleaseSampleFile.DOCUMENTATION)
    direct_push = released_checkout.git.commit_at(revision=UnresolvedRevision.head)
    released_checkout.git.run(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_FAST_FORWARD,
        GitOption.NO_EDIT,
        "feature",
    )
    merge = released_checkout.git.commit_at(revision=UnresolvedRevision.head)

    assert release_of(released_checkout).unreleased_commits() == (direct_push, merge)


# %% what a merge releases


def test_nothing_changed_since_the_latest_release_releases_nothing(released_checkout):
    """Nothing changed since the latest release releases nothing."""
    assert release_of(released_checkout).plan(merged=()) is None


def test_a_commit_a_release_already_contains_releases_nothing(released_checkout):
    """
    The case is a run started for a merge that a later merge's run, or a re-run, has
    already released.
    """
    change_and_commit(released_checkout, ReleaseSampleFile.PACKAGE_MODULE)
    change_and_commit(released_checkout, ReleaseSampleFile.SKILL)
    released_checkout.git.run(
        GitSubcommand.TAG, version(ReleaseSampleVersion.NEXT_PATCH).tag
    )
    released_checkout.git.run(
        GitSubcommand.CHECKOUT, GitOption.QUIET, f"{SymbolicReference.HEAD}~1"
    )

    assert release_of(released_checkout).plan(merged=()) is None


@pytest.mark.parametrize(
    "changed_file", list(ReleaseSampleFile), ids=lambda p: p._name_
)
def test_any_change_is_released_as_the_next_patch(released_checkout, changed_file):
    """
    The reported case was a hook gaining a call into the package while the plugin kept
    installing the release from before it.

    Any other change counts the same, so no list of shipped paths can leave one out.
    """
    change_and_commit(released_checkout, changed_file)

    planned = release_of(released_checkout).plan(
        merged=(merged(1, ReleaseSampleLabel.UNRELATED),)
    )

    assert planned == PlannedRelease(version=version(ReleaseSampleVersion.NEXT_PATCH))


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        ((VersionPart.MINOR.label,), ReleaseSampleVersion.NEXT_MINOR),
        ((VersionPart.MAJOR.label,), ReleaseSampleVersion.NEXT_MAJOR),
        (
            (VersionPart.MINOR.label, VersionPart.MAJOR.label),
            ReleaseSampleVersion.NEXT_MAJOR,
        ),
    ],
)
def test_a_labelled_pull_request_releases_its_part(released_checkout, labels, expected):
    """A labelled pull request releases its part."""
    change_and_commit(released_checkout, ReleaseSampleFile.PACKAGE_MODULE)

    planned = release_of(released_checkout).plan(merged=(merged(1, *labels),))

    assert planned == PlannedRelease(version=version(expected))


def test_several_merged_pull_requests_release_the_most_significant_part(
    released_checkout,
):
    """
    A run a later merge cancelled while it waited is released by that merge's run, so
    a minor label on the earlier pull request still counts.
    """
    change_and_commit(released_checkout, ReleaseSampleFile.PACKAGE_MODULE)

    planned = release_of(released_checkout).plan(
        merged=(merged(1, VersionPart.MINOR.label), merged(2))
    )

    assert planned == PlannedRelease(version=version(ReleaseSampleVersion.NEXT_MINOR))


def test_the_first_release_is_the_first_version(tmp_path):
    """The first release is the first version."""
    repository = ScratchRepository.create(parent_directory=tmp_path)
    repository.write(relative_path=ReleaseSampleFile.PACKAGE_MODULE, content="")
    repository.commit_everything(message="First")

    planned = release_of(repository).plan(merged=())

    assert planned == PlannedRelease(version=version(ReleaseSampleVersion.FIRST))


def test_a_planned_release_prints_its_tag():
    """A planned release prints its tag."""
    planned = PlannedRelease(version=version(ReleaseSampleVersion.NEXT_PATCH))

    assert planned.output_lines() == f"tag=v{ReleaseSampleVersion.NEXT_PATCH}"


# %% reading the merged pull requests


def test_a_pull_request_reached_by_several_commits_is_read_once(tmp_path):
    """
    A rebase merge puts each of a pull request's commits on the first-parent line, and
    GitHub returns the pull request for each.
    """
    listed = tmp_path / "pull-requests.json"
    listed.write_text(
        json.dumps(
            [
                pull_request_json(1, VersionPart.MINOR.label),
                pull_request_json(1, VersionPart.MINOR.label),
                pull_request_json(2),
            ]
        ),
        encoding="utf-8",
    )

    assert MergedPullRequest.read_all(path=listed) == (
        merged(1, VersionPart.MINOR.label),
        merged(2),
    )


@pytest.mark.parametrize("part", list(VersionPart), ids=str)
def test_a_part_s_own_label_releases_it(part):
    """A part s own label releases it."""
    assert PullRequestLabel(name=part.label).part is part


def test_any_other_label_releases_a_patch():
    """Any other label releases a patch."""
    assert PullRequestLabel(name=ReleaseSampleLabel.UNRELATED).part is VersionPart.PATCH


# %% when the workflow releases


class ReleaseGate(StrEnum):
    """
    What the release workflow waits for before it tags a commit.
    """

    BRANCH = "main"
    """
    The branch whose tested commits are released.
    """

    TESTS_PASSED = "github.event.workflow_run.conclusion == 'success'"
    """
    The condition that the Tests run it follows passed.
    """

    PUSHED = "github.event.workflow_run.event == 'push'"
    """
    The condition that the Tests run it follows tested a push, not a pull request.
    """

    TESTED_COMMIT = "${{ github.event.workflow_run.head_sha }}"
    """
    The commit the Tests run it follows tested.
    """

    PUSH_TESTED_WHATEVER_THE_BUDGET = "github.event_name == 'push' ||"
    """
    The clause that runs the test matrix on a push even past the daily budget.
    """

    TEST_JOB = "test"
    """
    The Tests workflow's job that runs the test matrix.
    """


def test_the_release_runs_when_a_tests_run_on_main_completes():
    """The release runs when a tests run on main completes."""
    workflow = DeclaredWorkflow.at(path=RepositoryLocation.RELEASE_WORKFLOW)
    tests_name = yaml.safe_load(
        RepositoryLocation.TESTS_WORKFLOW.read_text(encoding="utf-8")
    )[WorkflowFileKey.NAME]

    assert workflow.triggers == (
        Trigger(
            event=TriggerEvent.WORKFLOW_RUN,
            activity_types=frozenset({ActivityType.COMPLETED}),
            branches=frozenset({ReleaseGate.BRANCH}),
        ),
    )
    assert release_workflow_file()[True][TriggerEvent.WORKFLOW_RUN][
        WorkflowFileKey.WORKFLOWS
    ] == [tests_name]


@pytest.mark.parametrize(
    "clause", [ReleaseGate.TESTS_PASSED, ReleaseGate.PUSHED], ids=str
)
def test_the_release_job_runs_only_after_the_tests_of_a_push_passed(clause):
    """The release job runs only after the tests of a push passed."""
    (job,) = DeclaredWorkflow.at(path=RepositoryLocation.RELEASE_WORKFLOW).jobs

    assert clause in job.condition


def test_the_release_checks_out_the_commit_the_tests_ran_on():
    """The release checks out the commit the tests ran on."""
    (job,) = release_workflow_file()[WorkflowKey.JOBS].values()
    checkout = job[WorkflowFileKey.STEPS][0]

    assert checkout[WorkflowFileKey.WITH][WorkflowFileKey.REF] == (
        ReleaseGate.TESTED_COMMIT
    )


def test_a_push_runs_the_tests_whatever_the_budget():
    """A push runs the tests whatever the budget."""
    (test_job,) = (
        job
        for job in DeclaredWorkflow.at(path=RepositoryLocation.TESTS_WORKFLOW).jobs
        if job.identifier == ReleaseGate.TEST_JOB
    )

    assert ReleaseGate.PUSH_TESTED_WHATEVER_THE_BUDGET in test_job.condition


# %% the workflow's tag step


def release_step_script(
    *, running: ReleaseStepCommand = ReleaseStepCommand.PUSH
) -> str:
    """
    :param running: The command only the wanted step runs.
    :return: The shell that step of the release workflow runs.
    """
    (job,) = Workflow.read(path=RepositoryLocation.RELEASE_WORKFLOW).jobs.values()
    return next(
        step.command for step in job.steps if step.command and running in step.command
    )


@dataclass(frozen=True, kw_only=True)
class ReleaseStepFiles:
    """
    The files the workflow hands its tag step, standing in for a runner's.
    """

    directory: Path
    """
    Where they are, standing in for ``$RUNNER_TEMP``.
    """

    @property
    def summary(self) -> Path:
        """:return: The file standing in for ``$GITHUB_STEP_SUMMARY``."""
        return self.directory / "summary.md"

    @property
    def output(self) -> Path:
        """:return: The file standing in for ``$GITHUB_OUTPUT``."""
        return self.directory / "output"

    @property
    def pull_requests(self) -> Path:
        """:return: What the step before it read from GitHub."""
        return self.directory / "pull-requests.json"


def run_release_step(
    checkout: Path, files: ReleaseStepFiles, *labels: str
) -> subprocess.CompletedProcess[str]:
    """
    Run the tag step in *checkout*, as the workflow does, with this interpreter's
    package on the path.

    :param checkout: A clone whose ``origin`` is the scratch remote.
    :param files: The files the step reads and writes.
    :param labels: The labels of the one pull request merged since the latest release.
    :return: The finished step.
    """
    files.pull_requests.write_text(
        json.dumps([pull_request_json(1, *labels)]), encoding="utf-8"
    )
    return BashCommandRunner(project_root=checkout, script=release_step_script()).run(
        **{
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: os.pathsep.join(
                [
                    Path(sys.executable).parent.as_posix(),
                    os.environ[SearchPathVariable.EXECUTABLE_SEARCH_PATH],
                ]
            ),
            GitHubActionsVariable.STEP_SUMMARY: str(files.summary),
            GitHubActionsOutputVariable.OUTPUT: str(files.output),
            GitHubActionsVariable.RUNNER_TEMPORARY_DIRECTORY: str(files.directory),
            ReleaseWorkflowVariable.RELEASE_BRANCH: release_branch(),
            ReleaseWorkflowVariable.PLUGIN_RELEASE_BRANCH: plugin_release_branch(),
        }
    )


@dataclass(frozen=True, kw_only=True)
class PublishedCheckout:
    """
    A released checkout pushed to a scratch remote, and a clone of that remote standing in
    for the runner's checkout.
    """

    repository: ScratchRepository
    """
    The released checkout, with the scratch remote as its ``origin``.
    """

    runner: GitCommandRunner
    """
    Git in the runner's clone of the scratch remote.
    """

    def remote_commit(self, *, reference: str) -> GitCommit:
        """
        :param reference: A branch or tag on the scratch remote.
        :return: The commit it names there.
        """
        listed = self.runner.run(
            RemoteSubcommand.LIST_REMOTE, RemoteName.ORIGIN, reference
        )
        return GitCommit(object_hash=listed.split("\t", 1)[0])

    def merge(self, *, changed: Path = ReleaseSampleFile.PACKAGE_MODULE) -> GitCommit:
        """
        Push a change to the remote's ``main``, and check it out in the runner as the
        workflow's checkout does.

        :param changed: The file the change writes to.
        :return: The merged commit.
        """
        change_and_commit(self.repository, changed)
        self.repository.git.run(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            f"{SymbolicReference.HEAD}:main",
        )
        self.runner.run(
            RemoteSubcommand.FETCH, GitOption.QUIET, GitOption.TAGS, RemoteName.ORIGIN
        )
        self.runner.run(
            GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH, "origin/main"
        )
        return self.repository.git.commit_at(revision=UnresolvedRevision.head)


@pytest.fixture
def published_checkout(released_checkout, tmp_path) -> PublishedCheckout:
    """
    :return: The released checkout, published to a scratch remote with its tag.
    """
    remote = initialize_bare_repository(tmp_path / "origin.git")
    released_checkout.git.run(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.TAGS,
        str(remote),
        f"{SymbolicReference.HEAD}:main",
    )
    runner = tmp_path / "runner"
    GitCommandRunner(working_directory=tmp_path).run(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        GitOption.BRANCH,
        "main",
        str(remote),
        str(runner),
    )
    released_checkout.add_remote(name="origin", url=str(remote))
    return PublishedCheckout(
        repository=released_checkout, runner=GitCommandRunner(working_directory=runner)
    )


@pytest.fixture
def release_step_files(tmp_path) -> ReleaseStepFiles:
    """
    :return: An empty directory for the step's files.
    """
    directory = tmp_path / "runner-temp"
    directory.mkdir()
    return ReleaseStepFiles(directory=directory)


def test_the_release_step_tags_the_merge_commit_and_moves_the_release_branch_to_it(
    published_checkout, release_step_files
):
    """
    The merge commit is the release: ``main`` is left where the merge put it, and the
    release branch moves to the tag.
    """
    merge_commit = published_checkout.merge()

    result = run_release_step(
        published_checkout.runner.working_directory,
        release_step_files,
        VersionPart.MINOR.label,
    )

    assert result.returncode == 0, result.stderr
    tag = version(ReleaseSampleVersion.NEXT_MINOR).tag
    assert (
        published_checkout.remote_commit(
            reference=f"{ReferenceNamespace.BRANCHES}/main"
        )
        == merge_commit
    )
    assert (
        published_checkout.remote_commit(reference=f"{ReferenceNamespace.TAGS}/{tag}")
        == merge_commit
    )
    assert (
        published_checkout.remote_commit(
            reference=f"{ReferenceNamespace.BRANCHES}/{release_branch()}"
        )
        == merge_commit
    )
    assert release_step_files.output.read_text(encoding="utf-8") == f"tag={tag}\n"


def test_the_release_step_moves_the_plugin_release_branch_to_the_released_plugin(
    published_checkout, release_step_files
):
    """
    The branch holds the merge commit's plugin directory at its root, every file as
    merged but the manifest.
    """
    merge_commit = published_checkout.merge()

    result = run_release_step(
        published_checkout.runner.working_directory, release_step_files
    )

    assert result.returncode == 0, result.stderr
    plugin_commit = published_checkout.remote_commit(
        reference=f"{ReferenceNamespace.BRANCHES}/{plugin_release_branch()}"
    )
    changed = published_checkout.runner.run(
        GitSubcommand.DIFF,
        GitOption.NAME_ONLY,
        f"{merge_commit}:{BasstlerRepositoryLocation.PLUGIN.as_posix()}",
        str(plugin_commit),
    )
    assert (
        changed == ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin.as_posix()
    )


def released_manifest(checkout: PublishedCheckout, commit: GitCommit) -> dict[str, Any]:
    """
    :param checkout: The published checkout.
    :param commit: A commit of the plugin release branch.
    :return: The plugin manifest it holds.
    """
    return json.loads(
        checkout.runner.file_at(
            revision=commit,
            path=ReleaseRepositoryLocation.PLUGIN_MANIFEST.path_in_plugin,
        )
    )


def test_the_released_plugin_s_manifest_names_the_release_s_version(
    published_checkout, release_step_files
):
    """
    The manifest is the merged one with the release's version added.
    """
    merge_commit = published_checkout.merge()

    run_release_step(published_checkout.runner.working_directory, release_step_files)

    plugin_commit = published_checkout.remote_commit(
        reference=f"{ReferenceNamespace.BRANCHES}/{plugin_release_branch()}"
    )
    merged_manifest = json.loads(
        published_checkout.runner.file_at(
            revision=merge_commit, path=ReleaseSampleFile.PLUGIN_MANIFEST
        )
    )
    assert released_manifest(published_checkout, plugin_commit) == {
        **merged_manifest,
        "version": str(version(ReleaseSampleVersion.NEXT_PATCH)),
    }


def test_a_later_release_moves_the_plugin_release_branch_forward(
    published_checkout, release_step_files
):
    """
    The push moves the branch without forcing it, so each release's plugin commit
    descends from the one before.
    """
    published_checkout.merge()
    run_release_step(published_checkout.runner.working_directory, release_step_files)
    branch = f"{ReferenceNamespace.BRANCHES}/{plugin_release_branch()}"
    first = published_checkout.remote_commit(reference=branch)
    published_checkout.merge(changed=ReleaseSampleFile.SKILL)

    result = run_release_step(
        published_checkout.runner.working_directory, release_step_files
    )

    assert result.returncode == 0, result.stderr
    latest = published_checkout.remote_commit(reference=branch)
    assert published_checkout.runner.contains(candidate=first, descendant=latest)
    assert released_manifest(published_checkout, latest)["version"] == str(
        version(ReleaseSampleVersion.NEXT_PATCH).bumped(part=VersionPart.PATCH)
    )


def test_the_release_step_does_nothing_when_nothing_changed(
    published_checkout, release_step_files
):
    """The release step does nothing when nothing changed."""
    result = run_release_step(
        published_checkout.runner.working_directory, release_step_files
    )

    assert result.returncode == 0, result.stderr
    assert "Nothing changed" in release_step_files.summary.read_text(encoding="utf-8")
    assert not release_step_files.output.exists()


# %% the workflow's step reading the merged pull requests


class ReadStepVariable(StrEnum):
    """
    The variables the step reading the merged pull requests runs with.
    """

    REPOSITORY = "GITHUB_REPOSITORY"
    """
    The repository the workflow runs in, as ``owner/name``.
    """

    ANSWERS = "STUB_GH_ANSWERS"
    """
    The directory ``dataset/stubs/gh_answers_from_files.sh`` answers from.
    """


@dataclass(frozen=True, kw_only=True)
class MergedBranch:
    """
    A pull request GitHub reports merged into ``main``.
    """

    number: int
    """
    Its number.
    """

    name: str
    """
    The branch it merged.
    """

    head: GitCommit
    """
    The commit its branch ended at.
    """

    merge_commit: GitCommit
    """
    The commit that merged it.
    """

    labels: tuple[str, ...] = ()
    """
    The names of its labels.
    """

    @property
    def answer(self) -> dict[str, Any]:
        """:return: The pull request as GitHub's REST interface returns one."""
        return {
            **pull_request_json(self.number, *self.labels),
            "state": "closed",
            "merged_at": "2026-12-23T10:57:53Z",
            "merge_commit_sha": str(self.merge_commit),
            "head": {"ref": self.name, "sha": str(self.head)},
            "base": {"ref": ReleaseGate.BRANCH},
        }


@dataclass(frozen=True, kw_only=True)
class GitHubAnswers:
    """
    What GitHub answers about one repository, kept as files for a stubbed ``gh``.
    """

    directory: Path
    """
    The directory holding each answer at its REST path.
    """

    repository: Repository
    """
    The repository asked about.
    """

    def keep(self, *, path: str, answer: Any) -> None:
        """
        :param path: The REST path asked.
        :param answer: What GitHub answers.
        """
        file = self.directory / f"{path}.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=file).write(text=json.dumps(answer))

    def keep_merged(self, *branches: MergedBranch) -> None:
        """
        Answer for the merged pull requests themselves, alone and listed.

        :param branches: Every pull request merged since the latest release.
        """
        for branch in branches:
            self.keep(
                path=self.repository.pull_request_path(number=branch.number),
                answer=branch.answer,
            )
        self.keep(
            path=self.repository.pull_requests_path,
            answer=[branch.answer for branch in branches],
        )

    def keep_pull_request_of_commits(
        self, *, commits: list[GitCommit], branch: MergedBranch
    ) -> None:
        """
        :param commits: Commits of the default branch.
        :param branch: The one pull request GitHub associates with each of them.
        """
        for commit in commits:
            self.keep(
                path=f"{self.repository.api_path}/commits/{commit}/pulls",
                answer=[branch.answer],
            )


def merge_pull_request(
    repository: ScratchRepository, *, number: int, name: str, labels: tuple[str, ...]
) -> MergedBranch:
    """
    Merge a branch into the checked-out one, with the message GitHub gives a merge.

    :param repository: The scratch checkout.
    :param number: The pull request's number.
    :param name: The branch it merges.
    :param labels: The names of its labels.
    :return: The merged pull request.
    """
    repository.git.run(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_FAST_FORWARD,
        GitOption.MESSAGE,
        f"Merge pull request #{number} from owner/{name}",
        name,
    )
    return MergedBranch(
        number=number,
        name=name,
        head=repository.git.commit_at(revision=UnresolvedRevision(expression=name)),
        merge_commit=repository.git.commit_at(revision=UnresolvedRevision.head),
        labels=labels,
    )


@dataclass(frozen=True, kw_only=True)
class PullRequestReading:
    """
    The step reading the merged pull requests, run on a scratch checkout with a stubbed
    ``gh``.
    """

    checkout: ScratchRepository
    """
    The checkout it reads the unreleased commits of.
    """

    answers: GitHubAnswers
    """
    What GitHub answers.
    """

    files: ReleaseStepFiles
    """
    The files the step hands to the next one.
    """

    stub_bin: ExecutableStubDirectory
    """
    The directory holding the stubbed ``gh``.
    """

    def planned_release(self) -> PlannedRelease | None:
        """:return: The release planned from the pull requests the step read."""
        self.stub_bin.install(executable_name="gh", stub_name="gh_answers_from_files")
        result = BashCommandRunner(
            project_root=self.checkout.project_root,
            script=release_step_script(running=ReleaseStepCommand.READ_PULL_REQUESTS),
        ).run(
            **{
                SearchPathVariable.EXECUTABLE_SEARCH_PATH: self.stub_bin.ahead_of(
                    search_path=os.pathsep.join(
                        [
                            Path(sys.executable).parent.as_posix(),
                            os.environ[SearchPathVariable.EXECUTABLE_SEARCH_PATH],
                        ]
                    )
                ),
                GitHubActionsVariable.RUNNER_TEMPORARY_DIRECTORY: str(
                    self.files.directory
                ),
                ReadStepVariable.REPOSITORY: str(self.answers.repository),
                ReadStepVariable.ANSWERS: str(self.answers.directory),
            }
        )
        assert result.returncode == 0, result.stderr
        return release_of(self.checkout).plan(
            merged=MergedPullRequest.read_all(path=self.files.pull_requests)
        )


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_labelled_pull_request_landed_in_a_batch_releases_its_part(
    released_checkout: ScratchRepository,
    release_step_files: ReleaseStepFiles,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """
    A batch merges several pull requests' branches and lands them with one merge. GitHub
    marks each merged, and answers for every commit of the batch with the batch alone.

    It also lists the pull requests of earlier releases, whose labels count no more.
    """
    git = released_checkout.git
    released_tag = version(ReleaseSampleVersion.RELEASED).tag
    released_commit = git.commit_at(
        revision=UnresolvedRevision(expression=released_tag)
    )
    released = MergedBranch(
        number=3,
        name="released",
        head=released_commit,
        merge_commit=released_commit,
        labels=(VersionPart.MAJOR.label,),
    )
    git.run(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.NEW_BRANCH, "feature")
    change_and_commit(released_checkout, ReleaseSampleFile.PACKAGE_MODULE)
    git.run(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        GitOption.NEW_BRANCH,
        "batch",
        released_tag,
    )
    feature = merge_pull_request(
        released_checkout, number=1, name="feature", labels=(VersionPart.MINOR.label,)
    )
    git.run(GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH, released_tag)
    batch = merge_pull_request(released_checkout, number=2, name="batch", labels=())
    answers = GitHubAnswers(
        directory=tmp_path / "answers", repository=Repository.parse(text="owner/name")
    )
    answers.keep_merged(feature, batch, released)
    answers.keep_pull_request_of_commits(
        commits=[feature.head, feature.merge_commit, batch.merge_commit], branch=batch
    )

    planned = PullRequestReading(
        checkout=released_checkout,
        answers=answers,
        files=release_step_files,
        stub_bin=stub_bin,
    ).planned_release()

    assert planned == PlannedRelease(version=version(ReleaseSampleVersion.NEXT_MINOR))


@NEEDS_SCRIPT_AS_EXECUTABLE
def test_a_repository_without_a_release_yet_releases_its_first_version(
    release_step_files: ReleaseStepFiles,
    stub_bin: ExecutableStubDirectory,
    tmp_path: Path,
):
    """Its first commit is unreleased too, and has no parent."""
    repository = ScratchRepository.create(parent_directory=tmp_path)
    repository.write(relative_path=ReleaseSampleFile.PACKAGE_MODULE, content="")
    repository.commit_everything(message="First")
    answers = GitHubAnswers(
        directory=tmp_path / "answers", repository=Repository.parse(text="owner/name")
    )
    answers.keep_merged()

    planned = PullRequestReading(
        checkout=repository,
        answers=answers,
        files=release_step_files,
        stub_bin=stub_bin,
    ).planned_release()

    assert planned == PlannedRelease(version=version(ReleaseSampleVersion.FIRST))


# %% versions


@pytest.mark.parametrize(
    ("part", "expected"),
    [
        (VersionPart.PATCH, ReleaseSampleVersion.NEXT_PATCH),
        (VersionPart.MINOR, ReleaseSampleVersion.NEXT_MINOR),
        (VersionPart.MAJOR, ReleaseSampleVersion.NEXT_MAJOR),
    ],
)
def test_a_version_bumps_by_the_part_named(part, expected):
    """A version bumps by the part named."""
    assert version(ReleaseSampleVersion.RELEASED).bumped(part=part) == version(expected)


def test_a_version_that_is_not_three_numbers_is_refused_with_a_correction():
    """A version that is not three numbers is refused with a correction."""
    with pytest.raises(MalformedVersion, match="Suggestion: "):
        ReleaseVersion.parse(text=f"v{ReleaseSampleVersion.RELEASED}")


def test_a_release_runs_git_without_a_network_limit(tmp_path):
    """A release runs git without a network limit."""
    assert Release(checkout=tmp_path).git.silence_limit is None
