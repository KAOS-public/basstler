"""
Integration tests for plan-updates-since.sh, which diffs a plan's directory since a
baseline commit and prints the tracking-issue comments newer than it, run against a
scratch repository with stubbed ``gh`` and ``curl``.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from basstler.bash import LocatedProgram
from basstler.directory_tree import DirectoryTree
from basstler.git_configuration import GitConfigurationKey
from basstler.git_option import GitOption
from basstler.git_reference import SymbolicReference
from basstler.git_subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.constants import GitHubExecutable
from basstler.github.issue import PostedIssueComment
from basstler.locations import PluginLocation, ProjectLocation, RepositoryStateLocation
from basstler.text_file import TextFile
from basstler.plan.updates_since_support import (
    PlanUpdatesSinceMessage,
    PlanUpdatesSinceOption,
    no_default_repository_message,
)
from basstler_testing.constants.environment import (
    ScrubbedEnvironmentPrefix,
    SearchPathVariable,
)
from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.executable_stubs import (
    NEEDS_STUB_AHEAD_OF_GIT_TOOLS,
    ExecutableStubDirectory,
    path_hiding_executables,
)
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.script_runner import BashScriptRunner

PLAN_MANIFEST_NOT_STARTED = (DatasetLocation.DIRECTORY / "plan.yaml").read_text(
    encoding="utf-8"
)
PLAN_MANIFEST_IN_PROGRESS = (
    DatasetLocation.DIRECTORY / "plan-in-progress.yaml"
).read_text(encoding="utf-8")
PLAN_MANIFEST_WITH_TRACKING_ISSUE = (
    DatasetLocation.DIRECTORY / "plan-with-tracking-issue.yaml"
).read_text(encoding="utf-8")
PLAN_MANIFEST_TRACKING_ISSUE_NO_REPOSITORY = (
    DatasetLocation.DIRECTORY / "plan-tracking-issue-no-repository.yaml"
).read_text(encoding="utf-8")
PLAN_ROADMAP = (DatasetLocation.DIRECTORY / "roadmap.md").read_text(encoding="utf-8")

PLAN_ID = "test-plan"

OTHER_PLAN_ID = "other-plan"
"""
A second plan on the notes branch, for what checking one plan leaves of the others.
"""

TRACKING_ISSUE_REPOSITORY = "octo-org/octo-repo"
"""
The default_repository plan-with-tracking-issue.yaml sets.
"""

TRACKING_ISSUE_NUMBER = "55"
"""
The tracking_issue plan-with-tracking-issue.yaml sets.
"""

REMOVED_VARIABLE_PREFIXES = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GH_HOST",
    *ScrubbedEnvironmentPrefix,
)
"""
What every subprocess these tests run must not inherit: GitHub credentials, which would
reach GitHub, and personal-notes settings, which would change what a test asserts.
"""


def _run_git(*arguments: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """
    Run git with *arguments* in *cwd*, failing the test if it reports an error.
    """
    result = subprocess.run(
        [LocatedProgram.GIT, *arguments], cwd=cwd, capture_output=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr
    return result


def install_plan_updates_since(repository: ScratchRepository) -> None:
    """
    Copy plan-updates-since.sh and its dependencies into *repository*, then commit an
    initial commit - the common setup every test below builds on, whether or not it
    goes on to bootstrap a personal-notes branch too.

    :param repository: A fixture-built scratch repository.
    """
    repository.install_hook_scripts(
        PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT.name,
        PluginLocation.PLAN_UPDATES_SINCE_SCRIPT.name,
    )
    repository.install_package()
    repository.write(relative_path="README.md", content="scratch repo\n")
    repository.commit_everything(message="initial commit")


@pytest.fixture
def scratch_repo(scratch_repository: ScratchRepository) -> ScratchRepository:
    """
    scratch_repository with plan-updates-since.sh installed and a personal-notes branch
    bootstrapped with a placeholder file, checked out on a throwaway work branch.

    :param scratch_repository: The shared scratch repository fixture.
    :return: The prepared repository.
    """
    install_plan_updates_since(scratch_repository)
    scratch_repository.publish_notes_branch(
        files={ProjectLocation.PERSONAL_NOTES / "placeholder.md": "notes\n"}
    )
    scratch_repository.resolve_notes_remote_to()
    return scratch_repository


def write_plan_commit(
    repository: ScratchRepository,
    plan_id: str,
    manifest: str,
    roadmap: str,
    message: str,
) -> str:
    """
    Commit *manifest*/*roadmap* at ``.claude/personal/plans/<plan_id>/`` onto the
    personal-notes branch, via a throwaway clone so the repository's own checked-out
    branch and working tree are untouched.

    :param repository: A fixture-built scratch repository whose notes branch already
        exists (see ScratchRepository.publish_notes_branch).
    :param plan_id: The plan id to write under.
    :param manifest: The plan.yaml content to commit.
    :param roadmap: The roadmap.md content to commit.
    :param message: The commit message.
    :return: The new commit's SHA.
    """
    checkout = (
        repository.project_root.parent / f"seed-checkout-{message.replace(' ', '-')}"
    )
    DirectoryTree(root=checkout).remove()
    _run_git(
        RemoteSubcommand.CLONE,
        GitOption.QUIET,
        GitOption.BRANCH,
        ScratchBranch.PERSONAL_NOTES,
        str(repository.notes_remote_path),
        str(checkout),
        cwd=repository.project_root.parent,
    )
    _run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_NAME,
        "Scratch Repo",
        cwd=checkout,
    )
    _run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.USER_EMAIL,
        "scratch-repo@example.com",
        cwd=checkout,
    )
    plan_directory = checkout / ProjectLocation.PLANS / plan_id
    plan_directory.mkdir(parents=True, exist_ok=True)
    (plan_directory / "plan.yaml").write_text(manifest, encoding="utf-8")
    (plan_directory / "roadmap.md").write_text(roadmap, encoding="utf-8")
    _run_git(GitSubcommand.ADD, str(plan_directory), cwd=checkout)
    _run_git(
        GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, message, cwd=checkout
    )
    _run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        RemoteName.ORIGIN,
        ScratchBranch.PERSONAL_NOTES,
        cwd=checkout,
    )
    sha = _run_git(
        GitSubcommand.REVISION_PARSE, SymbolicReference.HEAD, cwd=checkout
    ).stdout.strip()
    DirectoryTree(root=checkout).remove()
    return sha


def run_plan_updates_since(
    repository: ScratchRepository, *arguments: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """
    Run the scratch repository's plan-updates-since.sh with *arguments*.

    :param repository: A fixture-built scratch repository.
    :param arguments: CLI arguments to pass to plan-updates-since.sh.
    :param env: Environment overrides applied on top of this process's own environment
        minus :data:`REMOVED_VARIABLE_PREFIXES`.
    :return: The finished subprocess.
    """
    return BashScriptRunner(
        project_root=repository.project_root,
        removed_variable_prefixes=REMOVED_VARIABLE_PREFIXES,
        script_path=(
            repository.plugin_root
            / PluginLocation.HOOKS.value.name
            / PluginLocation.PLAN_UPDATES_SINCE_SCRIPT.name
        ),
    ).run(*arguments, **(env or {}))


# %% argument validation


def test_missing_plan_id_fails_with_a_clear_message(scratch_repo: ScratchRepository):
    """
    Missing plan id fails with a clear message.
    """
    result = run_plan_updates_since(scratch_repo)
    assert result.returncode == 1
    assert result.stderr.startswith("Usage:")


def test_unreachable_personal_notes_branch_fails_clearly(
    scratch_repository: ScratchRepository,
):
    """
    Unreachable personal notes branch fails clearly.
    """
    install_plan_updates_since(scratch_repository)
    scratch_repository.resolve_notes_remote_to()

    result = run_plan_updates_since(scratch_repository, PLAN_ID)

    assert result.returncode == 1
    assert "doesn't exist yet" in result.stderr


def test_unknown_plan_id_fails_clearly(scratch_repo: ScratchRepository):
    """
    Unknown plan id fails clearly.
    """
    result = run_plan_updates_since(scratch_repo, "no-such-plan")

    assert result.returncode == 1
    assert "No such plan 'no-such-plan'" in result.stderr


def test_no_since_and_no_stamp_fails_with_a_clear_message(
    scratch_repo: ScratchRepository,
):
    """
    No since and no stamp fails with a clear message.
    """
    write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "seed"
    )

    result = run_plan_updates_since(scratch_repo, PLAN_ID)

    assert result.returncode == 1
    assert "No baseline SHA known" in result.stderr


# %% diffing the plan directory


def test_explicit_since_diffs_the_plan_directory(scratch_repo: ScratchRepository):
    """
    Explicit since diffs the plan directory.
    """
    sha_before = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )
    write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_IN_PROGRESS, PLAN_ROADMAP, "v2"
    )

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha_before
    )

    assert result.returncode == 0, result.stderr
    assert "-    status: not_started" in result.stdout
    assert "+    status: in_progress" in result.stdout


def test_no_changes_since_the_baseline_prints_a_clear_message(
    scratch_repo: ScratchRepository,
):
    """
    No changes since the baseline prints a clear message.
    """
    sha = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha
    )

    assert result.returncode == 0, result.stderr
    assert PlanUpdatesSinceMessage.NO_CHANGES in result.stdout


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (GitConfigurationKey.DIFF_EXTERNAL, "true"),
        (GitConfigurationKey.COLOR, "always"),
    ],
)
def test_a_change_is_printed_plainly_however_git_shows_a_diff(
    scratch_repo: ScratchRepository, setting: str, value: str
):
    """
    A person's settings for the diffs they read neither hide a plan's change nor colour
    it.
    """
    sha_before = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )
    write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_IN_PROGRESS, PLAN_ROADMAP, "v2"
    )
    scratch_repo.run_git(GitSubcommand.CONFIGURATION, setting, value)

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha_before
    )

    assert result.returncode == 0, result.stderr
    assert "+    status: in_progress" in result.stdout.splitlines()


# %% the recheck stamp


def test_uses_the_recorded_stamp_when_since_is_omitted(scratch_repo: ScratchRepository):
    """
    Uses the recorded stamp when since is omitted.
    """
    sha_before = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )
    stamp = scratch_repo.git.repository_state_path(
        location=RepositoryStateLocation.PLAN_STATE_SYNC_STAMP
    )
    stamp.parent.mkdir(parents=True)
    stamp.write_text(f"{sha_before}\n", encoding="utf-8")
    write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_IN_PROGRESS, PLAN_ROADMAP, "v2"
    )

    result = run_plan_updates_since(scratch_repo, PLAN_ID)

    assert result.returncode == 0, result.stderr
    assert "+    status: in_progress" in result.stdout


def test_stamp_is_updated_after_running(scratch_repo: ScratchRepository):
    """
    Stamp is updated after running.
    """
    sha = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha
    )
    assert result.returncode == 0, result.stderr
    stamp = scratch_repo.git.repository_state_path(
        location=RepositoryStateLocation.PLAN_STATE_SYNC_STAMP
    )
    assert stamp.read_text(encoding="utf-8").strip() == sha
    assert not (
        scratch_repo.project_root
        / ProjectLocation.CLAUDE_CODE_DIRECTORY
        / ".plan-state-sync-sha"
    ).exists()

    second_result = run_plan_updates_since(scratch_repo, PLAN_ID)
    assert second_result.returncode == 0, second_result.stderr
    assert PlanUpdatesSinceMessage.NO_CHANGES in second_result.stdout


@pytest.mark.parametrize(
    "baseline_is_recorded", [True, False], ids=["recorded", "given"]
)
def test_checking_one_plan_keeps_the_updates_of_another(
    scratch_repo: ScratchRepository, baseline_is_recorded: bool
):
    """
    Another plan is still compared with the baseline the first check started from,
    whether that was recorded or given.
    """
    write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )
    baseline = write_plan_commit(
        scratch_repo, OTHER_PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "other v1"
    )
    if baseline_is_recorded:
        scratch_repo.configuration_output(
            command="fetch_personal_notes_branch && record_plan_state_sync_stamp"
        )
    write_plan_commit(
        scratch_repo,
        OTHER_PLAN_ID,
        PLAN_MANIFEST_IN_PROGRESS,
        PLAN_ROADMAP,
        "other v2",
    )

    first_result = run_plan_updates_since(
        scratch_repo,
        PLAN_ID,
        *([] if baseline_is_recorded else [PlanUpdatesSinceOption.SINCE, baseline]),
    )
    result = run_plan_updates_since(scratch_repo, OTHER_PLAN_ID)

    assert first_result.returncode == 0, first_result.stderr
    assert result.returncode == 0, result.stderr
    assert "+    status: in_progress" in result.stdout


def test_a_session_start_replaces_the_baseline_of_a_checked_plan(
    scratch_repo: ScratchRepository,
):
    """
    What session start has read is not reported again for a plan checked before it.
    """
    baseline = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )
    first_result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, baseline
    )
    write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_IN_PROGRESS, PLAN_ROADMAP, "v2"
    )
    scratch_repo.configuration_output(
        command="fetch_personal_notes_branch && record_plan_state_sync_stamp"
    )

    result = run_plan_updates_since(scratch_repo, PLAN_ID)

    assert first_result.returncode == 0, first_result.stderr
    assert result.returncode == 0, result.stderr
    assert PlanUpdatesSinceMessage.NO_CHANGES in result.stdout


# %% tracking-issue comments


def test_no_tracking_issue_skips_the_comments_step(scratch_repo: ScratchRepository):
    """
    No tracking issue skips the comments step.
    """
    sha = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_NOT_STARTED, PLAN_ROADMAP, "v1"
    )

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha
    )

    assert result.returncode == 0, result.stderr
    assert PlanUpdatesSinceMessage.NO_TRACKING_ISSUE in result.stdout


def test_tracking_issue_without_default_repository_fails_clearly(
    scratch_repo: ScratchRepository,
):
    """
    Tracking issue without default repository fails clearly.
    """
    sha = write_plan_commit(
        scratch_repo,
        PLAN_ID,
        PLAN_MANIFEST_TRACKING_ISSUE_NO_REPOSITORY,
        PLAN_ROADMAP,
        "v1",
    )

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha
    )

    assert result.returncode == 1
    assert no_default_repository_message(PLAN_ID, TRACKING_ISSUE_NUMBER) in (
        result.stderr
    )


def test_prints_tracking_issue_comments_via_the_gh_backend(
    scratch_repo: ScratchRepository, stub_bin: ExecutableStubDirectory, tmp_path: Path
):
    """
    Prints tracking issue comments via the gh backend.
    """
    stub_bin.install(executable_name=GitHubExecutable.COMMAND_LINE)
    sha = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_WITH_TRACKING_ISSUE, PLAN_ROADMAP, "v1"
    )
    call_log = tmp_path / "gh-calls.txt"
    comment = PostedIssueComment(
        author_login="octocat", created_at="2026-08-01T00:00:00Z", body="Looks good"
    )
    comments_json = json.dumps([comment.to_json()])

    result = run_plan_updates_since(
        scratch_repo,
        PLAN_ID,
        PlanUpdatesSinceOption.SINCE,
        sha,
        env={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            "STUB_GH_ISSUE_COMMENTS_JSON": comments_json,
            "STUB_GH_CALL_LOG": str(call_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert comment.formatted() in result.stdout
    logged_call = call_log.read_text(encoding="utf-8")
    assert (
        f"repos/{TRACKING_ISSUE_REPOSITORY}/issues/{TRACKING_ISSUE_NUMBER}/comments"
        in logged_call
    )
    assert "since=" in logged_call


def test_prints_tracking_issue_comments_where_git_shows_signatures(
    scratch_repo: ScratchRepository,
    stub_bin: ExecutableStubDirectory,
    signed_commits_shown: None,
):
    """
    The baseline's date is read without what git says about its signature.
    """
    stub_bin.install(executable_name=GitHubExecutable.COMMAND_LINE)
    baseline = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_WITH_TRACKING_ISSUE, PLAN_ROADMAP, "v1"
    )
    comment = PostedIssueComment(
        author_login="octocat", created_at="2026-08-01T00:00:00Z", body="Looks good"
    )

    result = run_plan_updates_since(
        scratch_repo,
        PLAN_ID,
        PlanUpdatesSinceOption.SINCE,
        baseline,
        env={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of_inherited_path(),
            "STUB_GH_ISSUE_COMMENTS_JSON": json.dumps([comment.to_json()]),
        },
    )

    assert result.returncode == 0, result.stderr
    assert comment.formatted() in result.stdout


@NEEDS_STUB_AHEAD_OF_GIT_TOOLS
def test_prints_tracking_issue_comments_via_the_curl_fallback(
    scratch_repo: ScratchRepository, stub_bin: ExecutableStubDirectory, tmp_path: Path
):
    """
    Prints tracking issue comments via the curl fallback.
    """
    stub_bin.install(executable_name=GitHubExecutable.CURL)
    sha = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_WITH_TRACKING_ISSUE, PLAN_ROADMAP, "v1"
    )
    call_log = tmp_path / "curl-calls.txt"
    comment = PostedIssueComment(
        author_login="hubot", created_at="2026-08-01T01:00:00Z", body="Ship it"
    )
    comments_json = json.dumps([comment.to_json()])
    hidden_gh_path = path_hiding_executables(tmp_path, GitHubExecutable.COMMAND_LINE)

    result = run_plan_updates_since(
        scratch_repo,
        PLAN_ID,
        PlanUpdatesSinceOption.SINCE,
        sha,
        env={
            SearchPathVariable.EXECUTABLE_SEARCH_PATH: stub_bin.ahead_of(
                search_path=hidden_gh_path
            ),
            "GH_TOKEN": "a-token",
            "STUB_CURL_ISSUE_COMMENTS_JSON": comments_json,
            "STUB_CURL_CALL_LOG": str(call_log),
        },
    )

    assert result.returncode == 0, result.stderr
    assert comment.formatted() in result.stdout
    logged_call = call_log.read_text(encoding="utf-8")
    assert (
        f"repos/{TRACKING_ISSUE_REPOSITORY}/issues/{TRACKING_ISSUE_NUMBER}/comments"
        in logged_call
    )


def test_fails_when_neither_gh_nor_a_token_is_available(
    scratch_repo: ScratchRepository, tmp_path: Path
):
    """
    Fails when neither gh nor a token is available.
    """
    sha = write_plan_commit(
        scratch_repo, PLAN_ID, PLAN_MANIFEST_WITH_TRACKING_ISSUE, PLAN_ROADMAP, "v1"
    )
    hidden_gh_path = path_hiding_executables(tmp_path, GitHubExecutable.COMMAND_LINE)

    result = run_plan_updates_since(
        scratch_repo,
        PLAN_ID,
        PlanUpdatesSinceOption.SINCE,
        sha,
        env={SearchPathVariable.EXECUTABLE_SEARCH_PATH: hidden_gh_path},
    )

    assert result.returncode != 0
    assert "No GitHub credentials available" in result.stderr


def test_reads_a_tracking_issue_written_in_quotes(scratch_repo: ScratchRepository):
    """
    A quoted number names the same tracking issue as a bare one.
    """
    manifest = TextFile(
        path=DatasetLocation.DIRECTORY / "plan-with-quoted-tracking-issue.yaml"
    ).read()
    sha = write_plan_commit(scratch_repo, PLAN_ID, manifest, PLAN_ROADMAP, "v1")

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha
    )

    assert PlanUpdatesSinceMessage.NO_TRACKING_ISSUE not in result.stdout


@pytest.mark.parametrize("written", ["55abc", "0", '"0"'])
def test_reads_no_tracking_issue_from_what_is_no_issue_number(
    scratch_repo: ScratchRepository, written: str
):
    """
    Neither a number with more after it nor zero names an issue.
    """
    manifest = TextFile(
        path=DatasetLocation.DIRECTORY / "plan-with-quoted-tracking-issue.yaml"
    ).read()
    sha = write_plan_commit(
        scratch_repo,
        PLAN_ID,
        manifest.replace('"55"', written),
        PLAN_ROADMAP,
        "v1",
    )

    result = run_plan_updates_since(
        scratch_repo, PLAN_ID, PlanUpdatesSinceOption.SINCE, sha
    )

    assert PlanUpdatesSinceMessage.NO_TRACKING_ISSUE in result.stdout
